"""The brand visual showcase film, and the two validator heuristics it exposed.

The film is the artefact the owner reviews, so these tests pin the properties
that make it reviewable: the duration band the milestone asks for, coverage of
every template, captions that parse, and — the one that actually caught a
defect — that a card's backing panel is the background the card computed its
colours against.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from polymation.branding import templates as T
from polymation.captions.srt import parse_srt
from polymation.config.channel import ChannelConfig
from polymation.config.paths import Workspace
from polymation.errors import ProjectExistsError, RenderError
from polymation.rendering.brand_film import (
    BACKING_PANELS,
    SCENES,
    SHOWCASE_PROJECT_ID,
    backing_asset,
    build_brand_film,
    build_showcase_scenes,
    caption_text,
    scene_offset,
    total_frames,
    total_seconds,
)
from polymation.rendering.profiles import FINAL_PROFILE, PREVIEW_PROFILE
from polymation.timeline.validate import validate_timeline

FPS = 30


# --- shape --------------------------------------------------------------------


def test_the_film_is_inside_the_requested_duration_band() -> None:
    """60-90 seconds, per the milestone."""
    assert 60.0 <= total_seconds() <= 90.0
    assert total_frames() == 2280
    assert total_seconds() == 76.0


def test_the_duration_lands_on_a_whole_second() -> None:
    """So the duration assertion needs no tolerance for the target itself."""
    assert total_frames() % FPS == 0


def test_scene_offsets_tile_without_gaps() -> None:
    for index in range(len(SCENES)):
        expected = sum(frames for _, _, frames in SCENES[:index])
        assert scene_offset(index) == expected
    assert scene_offset(len(SCENES)) == total_frames()


def test_every_template_appears_in_the_film() -> None:
    """A template nobody can see is not reviewable."""
    demonstrated = {demonstrates for _, demonstrates, _ in SCENES}
    # archival_clean is the unbranded presentation of the archival template;
    # captioned_lower_third is the lower third plus burned-in captions.
    demonstrated -= {"archival_clean", "captioned_lower_third"}
    demonstrated |= {"archival_showcase", "lower_third"}

    expected = {name.value for name in T.TemplateName}
    assert demonstrated == expected, expected - demonstrated


def test_the_film_includes_an_unbranded_presentation() -> None:
    """Required by the brief, and genuinely needed."""
    assert any(demonstrates == "archival_clean" for _, demonstrates, _ in SCENES)


def test_the_film_shows_captions_and_a_lower_third_together() -> None:
    assert any(demonstrates == "captioned_lower_third" for _, demonstrates, _ in SCENES)


# --- the defect this file exists for -----------------------------------------


def test_a_cards_backing_panel_matches_the_background_it_computed_against(
    channel: ChannelConfig,
) -> None:
    """The cream-on-cream quotation, as a test.

    A card picks its text colours against the background it *declares*. The
    first cut of this film put a parchment panel under a card that had computed
    parchment text for an indigo background, so the quotation rendered
    cream-on-cream and was all but invisible — while every contrast check
    passed, because every check was asked about the declared background rather
    than the one the scene supplied.
    """
    asset_ids = {name: f"asset-{name}" for name in BACKING_PANELS.values()}
    # Keyed by colour *role* since M0.3.2, so a rebrand needs no change here.
    for role, panel in BACKING_PANELS.items():
        result = T.TemplateResult(
            template=T.TemplateName.QUOTE_CARD, background_color=channel.brand.role(role)
        )
        assert backing_asset(result, asset_ids, channel.brand) == asset_ids[panel]


def test_an_unbacked_background_is_refused_rather_than_guessed(
    channel: ChannelConfig,
) -> None:
    """The failing direction: silently defaulting is how the defect happened."""
    result = T.TemplateResult(
        template=T.TemplateName.QUOTE_CARD, background_color="palette:power_yellow"
    )
    with pytest.raises(RenderError, match="no generated panel"):
        backing_asset(result, {}, channel.brand)


def test_the_quotation_scene_uses_the_light_surface(channel: ChannelConfig) -> None:
    """And the template, not the caller, chooses the text colour for it."""
    quotation = T.quote_card(
        channel.brand,
        quote="世界が途切れずに続いていると感じてほしかった。",
        attribution="時田貴司",
        span=T.FrameSpan(start_frame=0, duration_frames=240),
        panel=channel.brand.role("surface_alt"),
    )
    assert quotation.background_color == channel.brand.role("surface_alt")
    text = next(o for o in quotation.overlays if o.overlay_id.endswith("-text"))
    # The template chooses text that works on the surface it was given; the
    # caller does not guess. On arcade purple that is white at 4.61:1.
    assert text.style.color == channel.brand.role("text_primary")


# --- captions -----------------------------------------------------------------


def test_the_captions_parse_as_srt() -> None:
    cues = parse_srt(caption_text(), fps=FPS)
    assert len(cues) >= len(SCENES)
    for cue in cues:
        assert cue.span.duration_frames > 0


def test_the_captions_are_in_chronological_order() -> None:
    cues = parse_srt(caption_text(), fps=FPS)
    starts = [cue.span.start_frame for cue in cues]
    assert starts == sorted(starts)


def test_no_caption_runs_past_the_end_of_the_film() -> None:
    cues = parse_srt(caption_text(), fps=FPS)
    assert max(cue.span.end_frame for cue in cues) <= total_frames()


def test_the_captions_exercise_japanese() -> None:
    """Captions go through the same text path as overlays, so this is the
    end-to-end Japanese caption claim."""
    from polymation.rendering.glyphs import contains_japanese

    assert any(contains_japanese(cue.lines[0]) for cue in parse_srt(caption_text(), fps=FPS))


# --- building -----------------------------------------------------------------


def test_building_the_film_produces_a_validatable_timeline(
    workspace: Workspace, channel: ChannelConfig
) -> None:
    build = build_brand_film(workspace, channel)
    timeline = build.bundle.timeline
    assert timeline is not None
    assert timeline.total_frames == total_frames()
    assert len(timeline.scenes) == len(SCENES)
    assert timeline.captions.burn_in is True
    assert timeline.captions.srt_path == "captions/showcase.srt"


def test_the_film_validates_clean_at_both_profiles(
    workspace: Workspace, channel: ChannelConfig
) -> None:
    """Warnings included. A specimen that trips its own guards is a poor specimen."""
    build = build_brand_film(workspace, channel)
    timeline = build.bundle.timeline
    assert timeline is not None

    for profile in (PREVIEW_PROFILE, FINAL_PROFILE):
        report = validate_timeline(build.bundle, timeline, profile, verify_checksums=False)
        assert report.errors == [], [f.message for f in report.errors]
        assert report.warnings == [], [f.message for f in report.warnings]


def test_the_film_uses_the_brands_caption_style(
    workspace: Workspace, channel: ChannelConfig
) -> None:
    build = build_brand_film(workspace, channel)
    timeline = build.bundle.timeline
    assert timeline is not None
    expected = T.caption_style(channel.brand)
    assert timeline.captions.placement.style.font_family == expected.font_family
    assert timeline.captions.placement.style.japanese_font_family == "Noto Sans JP"


def test_every_film_overlay_can_set_japanese(workspace: Workspace, channel: ChannelConfig) -> None:
    """No overlay in the film may be one Japanese word away from refusing."""
    build = build_brand_film(workspace, channel)
    timeline = build.bundle.timeline
    assert timeline is not None
    for scene in timeline.scenes:
        for overlay in scene.all_overlays() if hasattr(scene, "all_overlays") else scene.overlays:
            if overlay.is_text:
                assert overlay.style.japanese_font_family is not None, overlay.overlay_id


def test_rebuilding_without_recreate_is_refused(
    workspace: Workspace, channel: ChannelConfig
) -> None:
    build_brand_film(workspace, channel)
    with pytest.raises(ProjectExistsError):
        build_brand_film(workspace, channel)


def test_recreate_replaces_the_project(workspace: Workspace, channel: ChannelConfig) -> None:
    build_brand_film(workspace, channel)
    again = build_brand_film(workspace, channel, recreate=True)
    assert again.recreated is True
    assert again.bundle.project_id == SHOWCASE_PROJECT_ID


def test_the_films_assets_are_all_generated(workspace: Workspace, channel: ChannelConfig) -> None:
    """No third-party material, asserted rather than asserted in prose."""
    build = build_brand_film(workspace, channel)
    for asset in build.bundle.assets.assets:
        assert "brand_film" in asset.original_source
    for path in build.generated_assets:
        assert Path(path).is_file()


def test_the_films_narration_is_marked_draft(workspace: Workspace, channel: ChannelConfig) -> None:
    """It is a tone. Nothing may present it as narration."""
    build = build_brand_film(workspace, channel)
    assert build.bundle.script.scenes
    for scene in build.bundle.script.scenes:
        assert scene.status.value == "draft"
    joined = " ".join(build.bundle.script.editorial_notes).lower()
    assert "not an episode" in joined
    assert "synthetic tone" in joined


def test_the_scenes_are_built_from_the_real_templates(
    channel: ChannelConfig,
) -> None:
    """Hand-placed overlays would make the film a demonstration of itself."""
    asset_ids = {
        name: f"asset-{index}"
        for index, name in enumerate(
            [
                "card_dark",
                "card_light",
                "textured",
                "archival_4x3",
                "annotation_layer",
                "tone",
            ]
        )
    }
    asset_ids["_annotation_layer_path"] = "build/test-annotation-layer.png"
    Path("build").mkdir(exist_ok=True)

    scenes = build_showcase_scenes(channel, asset_ids)
    assert len(scenes) == len(SCENES)

    identifiers = [overlay.overlay_id for scene in scenes for overlay in scene.overlays]
    # Template-generated identifiers, prefixed by the scene that placed them.
    assert any(identifier.startswith("scene-01-title-") for identifier in identifiers)
    assert any("tl-year-" in identifier for identifier in identifiers)
    assert any("evid-" in identifier for identifier in identifiers)
    assert any("chapter-" in identifier for identifier in identifiers)


def test_the_clean_scene_really_has_no_overlays(channel: ChannelConfig) -> None:
    asset_ids = {
        name: f"asset-{index}"
        for index, name in enumerate(
            ["card_dark", "card_light", "textured", "archival_4x3", "annotation_layer", "tone"]
        )
    }
    asset_ids["_annotation_layer_path"] = "build/test-annotation-layer.png"
    Path("build").mkdir(exist_ok=True)

    scenes = build_showcase_scenes(channel, asset_ids)
    clean = next(scene for scene in scenes if scene.scene_id == "scene-03")
    assert clean.overlays == []
    assert len(clean.shots) == 1


# --- the validator heuristics the film exposed -------------------------------


def test_a_hairline_rule_is_not_reported_as_vanishingly_small() -> None:
    """Judged by area alone, every divider in the brand looks like a mistake.

    A timeline tick 6px wide and 24px tall is 0.004% of a 1920x1080 frame and
    perfectly visible on screen.
    """
    from polymation.timeline.validate import _is_rule

    assert _is_rule(0.003, 0.022, FINAL_PROFILE), "a vertical tick is a rule"
    assert _is_rule(0.08, 0.005, FINAL_PROFILE), "a horizontal divider is a rule"


def test_a_genuinely_invisible_overlay_is_still_reported() -> None:
    """The failing direction: the guard must still catch real mistakes."""
    from polymation.timeline.validate import _is_rule

    assert not _is_rule(0.0005, 0.0005, FINAL_PROFILE), "sub-pixel both ways"
    assert not _is_rule(0.0005, 0.5, FINAL_PROFILE), "sub-pixel thickness"
    assert not _is_rule(0.003, 0.002, FINAL_PROFILE), "too short to read as a rule"


def test_a_tick_that_is_sub_pixel_at_preview_is_reported_there() -> None:
    """Profile-dependent, which is the point of passing the profile in."""
    from polymation.timeline.validate import _is_rule

    assert _is_rule(0.0025, 0.022, FINAL_PROFILE)
    assert not _is_rule(0.0015, 0.022, PREVIEW_PROFILE)


def test_safe_area_offsets_are_judged_after_scaling(
    workspace: Workspace, channel: ChannelConfig
) -> None:
    """A timeline must not change its mind about safety between profiles.

    The offset heuristic compared authored pixels against the *profile's* safe
    area without scaling them, so the same timeline warned at preview and not
    at final. The renderer scales offsets; the check has to as well.
    """
    build = build_brand_film(workspace, channel)
    timeline = build.bundle.timeline
    assert timeline is not None

    codes = []
    for profile in (PREVIEW_PROFILE, FINAL_PROFILE):
        report = validate_timeline(build.bundle, timeline, profile, verify_checksums=False)
        codes.append({finding.code for finding in report.warnings})
    assert codes[0] == codes[1], f"preview {codes[0]} vs final {codes[1]}"


# --- commercial-readiness invariant (COMMERCIAL_READINESS.md R6) --------------


def test_no_font_is_ever_a_project_asset(workspace: Workspace, channel: ChannelConfig) -> None:
    """Bundled fonts must not become customer-downloadable production assets.

    The vendored faces are a *package resource*, not project media: they live in
    ``src/polymation/branding/fonts/`` and ``import_asset`` is only ever called
    on generated media. So a project's asset collection is incapable of carrying
    a font, and an export assembled from that collection cannot leak one.

    SIL OFL 1.1 permits bundling fonts with software and redistributing them,
    which is why vendoring is allowed (D-020). It does not make them a product:
    selling the files as a standalone downloadable asset is a different act. The
    boundary this test pins is exactly that distinction.

    Built on the showcase because it is the project with the most generated
    assets — if a font were going to slip in anywhere, it would be here.
    """
    build = build_brand_film(workspace, channel)
    font_suffixes = {".otf", ".ttf", ".ttc", ".woff", ".woff2"}

    assert build.bundle.assets.assets, "the showcase should have imported assets"
    for asset in build.bundle.assets.assets:
        stored = Path(asset.path)
        assert stored.suffix.lower() not in font_suffixes, f"{asset.asset_id}: {stored}"
        assert "fonts/" not in asset.path.replace("\\", "/")
        assert "branding/fonts" not in (asset.original_source or "")

    # And nothing on disk under the project is a font either, which catches a
    # font copied in by something other than import_asset.
    for path in build.bundle.root.rglob("*"):
        if path.is_file():
            assert path.suffix.lower() not in font_suffixes, path
