"""The four templates added in M0.3.1, the colour roles, and layout stress.

The stress tests exist because every layout defect found in this project so far
was found by rendering something at a realistic size and looking at it, never by
a unit test on a short string. So these feed the templates the inputs that
actually break layouts — long titles, Japanese titles, mixed scripts, crowded
timelines, missing optional fields — and assert that the result is either
correct or an *actionable error*, never silently illegible.
"""

from __future__ import annotations

from itertools import pairwise
from pathlib import Path

import pytest
from PIL import Image

from polymation.branding import templates as T
from polymation.branding.annotations import (
    Annotation,
    MarkShape,
    SourceRect,
    map_source_rect,
    render_annotation_layer,
    source_display_box,
)
from polymation.branding.legibility import safe_area
from polymation.branding.showcase import (
    ARCHIVAL_SOURCE_HEIGHT,
    ARCHIVAL_SOURCE_WIDTH,
    ShowcaseCard,
    render_card,
    showcase_annotations,
)
from polymation.branding.surfaces import (
    Surface,
    decorative_only,
    is_decorative_only,
    is_text_bearing,
    pairing_permitted,
    panel_surface,
    scheme_for,
    surface_of,
    text_bearing,
)
from polymation.branding.typography import TypeRole, measure_role
from polymation.config.channel import ChannelConfig
from polymation.rendering.profiles import FINAL_PROFILE, PREVIEW_PROFILE
from polymation.schemas.timeline import OverlayKind, ShotFitMode
from polymation.schemas.timing import FrameSpan
from polymation.validation.findings import Severity

SPAN = FrameSpan(start_frame=0, duration_frames=300)
LONG_SPAN = FrameSpan(start_frame=0, duration_frames=600)

LONG_ENGLISH_TITLE = (
    "Why Chrono Trigger Still Feels Like an Adventure Thirty Years After Its Release"
)
LONG_JAPANESE_TITLE = "クロノ・トリガーが三十年経っても冒険のように感じられる理由について"
MIXED_TITLE = "クロノ・トリガー and the Shape of a 1995 Adventure"


def errors(result: T.TemplateResult) -> list[str]:
    return [f.code for f in result.findings if f.severity is Severity.ERROR]


def warnings(result: T.TemplateResult) -> list[str]:
    return [f.code for f in result.findings if f.severity is Severity.WARNING]


# --- colour roles -------------------------------------------------------------


def test_every_surface_is_comfortable(channel: ChannelConfig) -> None:
    """All three surfaces clear the 4.5:1 target, not merely the floor."""
    for surface in Surface:
        scheme = scheme_for(surface, channel.brand)
        assert scheme.legible, surface
        assert scheme.comfortable, f"{surface}: {scheme.to_dict()}"


def test_the_approved_palette_has_no_unusable_colour(channel: ChannelConfig) -> None:
    """A measured improvement over the palette the owner rejected.

    The old palette had a colour that could not carry comfortable text against
    anything (vermilion, best case 3.79:1), so it was decoration only. Every
    colour in the approved palette can bear text in some pairing, which is why
    the templates no longer need a decorative-only category to route around.
    """
    assert decorative_only(channel.brand) == frozenset()
    assert text_bearing(channel.brand) == frozenset(channel.brand.palette.names)
    for name in channel.brand.palette.names:
        assert is_text_bearing(f"palette:{name}", channel.brand)
        assert not is_decorative_only(f"palette:{name}", channel.brand)


def test_the_deprecated_palette_still_classifies_its_accent_as_decoration(
    workspace: object,
) -> None:
    """The derivation reproduces D-024's hand-written conclusion.

    That conclusion was written by hand in M0.3.1 and is now derived by
    measurement. Checking it against the old palette is the evidence that
    deriving it was safe rather than merely tidier.
    """
    from polymation.config.channel import load_channel_config
    from polymation.config.paths import Workspace

    classic = load_channel_config(workspace, "polymation-classic").brand  # type: ignore[arg-type]
    assert decorative_only(classic) == frozenset({"vermilion"})
    assert is_decorative_only("palette:vermilion", classic)
    del Workspace


def test_every_surface_names_an_accent(channel: ChannelConfig) -> None:
    """A surface with no comfortable accent must still report one, not crash.

    The alt surface genuinely has none: no accent reaches 4.5:1 on arcade
    purple. It falls back to the primary text colour rather than offering a
    colour that does not work.
    """
    for surface in Surface:
        scheme = scheme_for(surface, channel.brand)
        assert scheme.accent
        if not scheme.accents:
            assert scheme.accent == scheme.primary_text


def test_a_colour_is_never_permitted_on_itself(channel: ChannelConfig) -> None:
    for name in channel.brand.palette.names:
        spec = f"palette:{name}"
        assert not pairing_permitted(spec, spec, channel.brand)


def test_a_panel_surface_always_differs_from_its_background(
    channel: ChannelConfig,
) -> None:
    for surface in Surface:
        background = scheme_for(surface, channel.brand).background
        assert panel_surface(background, channel.brand) is not surface_of(background, channel.brand)


def test_a_non_palette_background_gets_a_panel_surface(
    channel: ChannelConfig,
) -> None:
    """Over a photograph, any declared surface is better than none."""
    assert panel_surface("#7F7F7F", channel.brand) in set(Surface)


# --- T02 archival showcase ----------------------------------------------------


@pytest.mark.parametrize(
    ("width", "height", "expected_bars"),
    [
        (640, 480, True),
        (1440, 1080, True),
        (1920, 1080, False),
        (2048, 858, False),
    ],
)
def test_archival_fit_preserves_aspect_and_reports_bars(
    width: int, height: int, expected_bars: bool
) -> None:
    fit = T.archival_fit(width, height)
    assert fit.fit_mode is ShotFitMode.CONTAIN, "archival material is never cropped"
    assert fit.needs_pillarbox is expected_bars
    assert fit.source_ratio == pytest.approx(width / height)


def test_a_four_by_three_source_leaves_an_eighth_of_the_frame_each_side() -> None:
    """4:3 in 16:9 is 0.75 of the width, so 0.125 per bar. Arithmetic, asserted."""
    fit = T.archival_fit(640, 480)
    assert fit.pillarbox_fraction == pytest.approx(0.125)


def test_archival_fit_rejects_a_degenerate_source() -> None:
    with pytest.raises(ValueError, match="must be positive"):
        T.archival_fit(0, 480)


def test_the_archival_showcase_can_present_media_unbranded(channel: ChannelConfig) -> None:
    """A template that cannot get out of the way gets used less."""
    result = T.archival_showcase(
        channel.brand,
        span=SPAN,
        source_width=640,
        source_height=480,
        title="Chrono Trigger",
        clean=True,
    )
    assert result.overlays == []
    assert result.archival_fit is not None
    assert result.archival_fit.fit_mode is ShotFitMode.CONTAIN


def test_branded_pillarboxing_is_the_background_not_a_panel(channel: ChannelConfig) -> None:
    """Panels were tried and removed: an overlay anchors inside the safe area.

    A bar-width panel at MIDDLE_LEFT therefore lands on the image rather than
    in the bar — visible immediately on a render, invisible to every check.
    """
    branded = T.archival_showcase(
        channel.brand, span=SPAN, source_width=640, source_height=480, pillarbox=True
    )
    plain = T.archival_showcase(
        channel.brand, span=SPAN, source_width=640, source_height=480, pillarbox=False
    )
    assert branded.pillarbox_color == channel.brand.role("surface_primary")
    assert plain.pillarbox_color == "#000000"
    for overlay in branded.overlays:
        if overlay.kind is OverlayKind.COLOR_PANEL:
            assert overlay.width_fraction is not None
            assert overlay.width_fraction < 0.05, "no bar-width panels"


def test_the_archival_showcase_sets_a_japanese_title(channel: ChannelConfig) -> None:
    result = T.archival_showcase(
        channel.brand,
        span=SPAN,
        source_width=640,
        source_height=480,
        title="Chrono Trigger",
        japanese_title="クロノ・トリガー",
        year=1995,
        platform="Super Famicom",
    )
    japanese = next(o for o in result.overlays if o.overlay_id.endswith("japanese-title"))
    assert japanese.text == "クロノ・トリガー"
    assert japanese.style.japanese_font_family == "Noto Sans JP"
    assert errors(result) == []


def test_the_archival_metadata_joins_year_and_platform(channel: ChannelConfig) -> None:
    result = T.archival_showcase(
        channel.brand,
        span=SPAN,
        source_width=640,
        source_height=480,
        year=1995,
        platform="Super Famicom",
    )
    metadata = next(o for o in result.overlays if o.overlay_id.endswith("metadata"))
    assert "1995" in (metadata.text or "")
    assert "SUPER FAMICOM" in (metadata.text or "")


def test_the_archival_showcase_tolerates_every_field_being_absent(
    channel: ChannelConfig,
) -> None:
    result = T.archival_showcase(channel.brand, span=SPAN, source_width=1920, source_height=1080)
    assert result.overlays == []
    assert errors(result) == []


# --- T04 historical timeline --------------------------------------------------


EVENTS = [
    T.TimelineEvent(1987, "Final Fantasy", "Famicom"),
    T.TimelineEvent(1995, "Chrono Trigger", "Super Famicom"),
    T.TimelineEvent(2001, "Final Fantasy X", "PlayStation 2"),
    T.TimelineEvent(2006, "Okami", "PlayStation 2"),
]


def test_even_spacing_does_not_claim_chronology(channel: ChannelConfig) -> None:
    """The one thing the brief forbids, enforced in the drawing, not a caption."""
    result = T.historical_timeline(
        channel.brand, events=EVENTS, span=LONG_SPAN, placement=T.TimelinePlacement.EVEN
    )
    assert result.implies_chronology is False
    axis = [o for o in result.overlays if o.overlay_id.endswith("-axis")]
    assert axis == [], "an even timeline must draw no continuous axis"


def test_proportional_spacing_draws_a_continuous_axis(channel: ChannelConfig) -> None:
    result = T.historical_timeline(
        channel.brand,
        events=EVENTS,
        span=LONG_SPAN,
        placement=T.TimelinePlacement.PROPORTIONAL,
    )
    assert result.implies_chronology is True
    axis = next(o for o in result.overlays if o.overlay_id.endswith("-axis"))
    assert axis.width_fraction == pytest.approx(T.TIMELINE_TRACK_FRACTION)


def test_proportional_positions_follow_the_dates() -> None:
    positions = T.timeline_positions(EVENTS, T.TimelinePlacement.PROPORTIONAL)
    assert positions[0] == pytest.approx(0.0)
    assert positions[-1] == pytest.approx(1.0)
    # 1995 is 8 years into a 19-year span.
    assert positions[1] == pytest.approx((1995 - 1987) / (2006 - 1987))


def test_even_positions_ignore_the_dates() -> None:
    positions = T.timeline_positions(EVENTS, T.TimelinePlacement.EVEN)
    assert positions == [0.0, pytest.approx(1 / 3), pytest.approx(2 / 3), 1.0]


def test_a_single_event_sits_in_the_middle() -> None:
    for placement in T.TimelinePlacement:
        assert T.timeline_positions(EVENTS[:1], placement) == [0.5]


def test_events_all_in_one_year_fall_back_to_even_spacing() -> None:
    same = [T.TimelineEvent(1995, f"Game {index}") for index in range(3)]
    positions = T.timeline_positions(same, T.TimelinePlacement.PROPORTIONAL)
    assert positions == [0.0, 0.5, 1.0]


def test_events_are_sorted_so_history_is_never_out_of_order(
    channel: ChannelConfig,
) -> None:
    shuffled = [EVENTS[2], EVENTS[0], EVENTS[3], EVENTS[1]]
    result = T.historical_timeline(channel.brand, events=shuffled, span=LONG_SPAN)
    years = [int(o.text or 0) for o in result.overlays if "-year-" in o.overlay_id and o.text]
    assert years == sorted(years)


def test_an_empty_timeline_is_an_error_not_an_empty_card(channel: ChannelConfig) -> None:
    result = T.historical_timeline(channel.brand, events=[], span=LONG_SPAN)
    assert "timeline_has_no_events" in errors(result)


def test_a_crowded_timeline_reports_a_collision(channel: ChannelConfig) -> None:
    """Measured from real label widths, so it reflects what will be drawn."""
    crowded = [
        T.TimelineEvent(1990 + index, f"A Fairly Long Game Title {index}") for index in range(9)
    ]
    result = T.historical_timeline(channel.brand, events=crowded, span=LONG_SPAN)
    assert "timeline_labels_collide" in errors(result)


def test_a_roomy_timeline_reports_no_collision(channel: ChannelConfig) -> None:
    """The failing direction of the collision guard."""
    roomy = [T.TimelineEvent(1990, "Early"), T.TimelineEvent(2000, "Late")]
    result = T.historical_timeline(channel.brand, events=roomy, span=LONG_SPAN)
    assert "timeline_labels_collide" not in errors(result)


def test_dense_japanese_labels_are_measured_too(channel: ChannelConfig) -> None:
    """A Japanese label wraps differently, so it must be measured, not guessed."""
    japanese = [
        T.TimelineEvent(1987 + index * 2, "ファイナルファンタジーシリーズの作品")
        for index in range(6)
    ]
    result = T.historical_timeline(channel.brand, events=japanese, span=LONG_SPAN)
    assert "timeline_labels_collide" in errors(result)


def test_a_timeline_without_notes_still_renders(channel: ChannelConfig) -> None:
    bare = [T.TimelineEvent(1995, "Chrono Trigger"), T.TimelineEvent(2001, "Okami")]
    result = T.historical_timeline(channel.brand, events=bare, span=LONG_SPAN)
    assert not any(o.overlay_id.endswith("-note-01") for o in result.overlays)
    assert errors(result) == []


# --- T05 annotated evidence ---------------------------------------------------


def test_annotations_land_at_the_same_frame_fraction_at_both_profiles() -> None:
    """The alignment claim: declare once, correct at every output size."""
    rect = SourceRect(x=0.30, y=0.25, width=0.22, height=0.30)
    fractions = []
    for profile in (FINAL_PROFILE, PREVIEW_PROFILE):
        placement = map_source_rect(
            rect,
            source_width=640,
            source_height=480,
            frame_width=profile.width,
            frame_height=profile.height,
        )
        fractions.append(
            (placement.center[0] / profile.width, placement.center[1] / profile.height)
        )
    assert fractions[0] == pytest.approx(fractions[1], abs=1e-4)


def test_contain_and_cover_place_an_annotation_differently() -> None:
    """If these matched, the mapping would be ignoring the fit mode."""
    rect = SourceRect(x=0.1, y=0.1, width=0.2, height=0.2)
    contained = map_source_rect(
        rect,
        source_width=640,
        source_height=480,
        frame_width=1920,
        frame_height=1080,
        fit_mode=ShotFitMode.CONTAIN,
    )
    covered = map_source_rect(
        rect,
        source_width=640,
        source_height=480,
        frame_width=1920,
        frame_height=1080,
        fit_mode=ShotFitMode.COVER,
    )
    assert (contained.x, contained.y) != (covered.x, covered.y)
    assert covered.width > contained.width


def test_a_covered_source_can_push_an_annotation_off_screen() -> None:
    """COVER overflows the frame, so an edge target is genuinely not visible."""
    edge = SourceRect(x=0.0, y=0.0, width=0.1, height=0.1)
    placement = map_source_rect(
        edge,
        source_width=640,
        source_height=480,
        frame_width=1920,
        frame_height=1080,
        fit_mode=ShotFitMode.COVER,
    )
    assert not placement.visible


def test_an_off_screen_annotation_is_reported_as_an_error(channel: ChannelConfig) -> None:
    annotations = [
        Annotation(target=SourceRect(x=0.0, y=0.0, width=0.1, height=0.1), label="Edge", number=1)
    ]
    placements = [
        map_source_rect(
            annotations[0].target,
            source_width=640,
            source_height=480,
            frame_width=1920,
            frame_height=1080,
            fit_mode=ShotFitMode.COVER,
        )
    ]
    result = T.annotated_evidence(
        channel.brand,
        span=LONG_SPAN,
        annotation_asset_id="layer",
        annotations=annotations,
        placements=placements,
        heading="Edge case",
    )
    assert "annotation_target_off_screen" in errors(result)


def test_mismatched_annotations_and_placements_are_refused(channel: ChannelConfig) -> None:
    with pytest.raises(ValueError, match="placements"):
        T.annotated_evidence(
            channel.brand,
            span=LONG_SPAN,
            annotation_asset_id="layer",
            annotations=showcase_annotations(),
            placements=[],
        )


def test_a_source_rect_outside_the_source_is_refused() -> None:
    with pytest.raises(ValueError, match="outside the source"):
        SourceRect(x=1.5, y=0.0, width=0.1, height=0.1)
    with pytest.raises(ValueError, match="past the source"):
        SourceRect(x=0.9, y=0.0, width=0.3, height=0.1)
    with pytest.raises(ValueError, match="must be positive"):
        SourceRect(x=0.1, y=0.1, width=0.0, height=0.1)


def test_the_annotation_layer_is_full_frame_and_mostly_transparent(
    channel: ChannelConfig, tmp_path: Path
) -> None:
    destination = tmp_path / "layer.png"
    render_annotation_layer(
        showcase_annotations(),
        channel.brand,
        source_width=ARCHIVAL_SOURCE_WIDTH,
        source_height=ARCHIVAL_SOURCE_HEIGHT,
        frame_width=1920,
        frame_height=1080,
        destination=destination,
    )
    with Image.open(destination) as layer:
        assert layer.size == (1920, 1080)
        assert layer.mode == "RGBA"
        alpha = layer.getchannel("A")
        # Marks are outlines, so the layer must be overwhelmingly transparent.
        transparent = alpha.histogram()[0]
        assert transparent > 0.9 * 1920 * 1080


def test_the_annotation_layer_draws_in_the_accent_colour(
    channel: ChannelConfig, tmp_path: Path
) -> None:
    destination = tmp_path / "layer.png"
    render_annotation_layer(
        showcase_annotations(),
        channel.brand,
        source_width=ARCHIVAL_SOURCE_WIDTH,
        source_height=ARCHIVAL_SOURCE_HEIGHT,
        frame_width=1920,
        frame_height=1080,
        destination=destination,
    )
    accent = channel.brand.role_hex("accent_primary")
    expected = tuple(int(accent[index : index + 2], 16) for index in (1, 3, 5))
    with Image.open(destination) as layer:
        colours = {colour for _, colour in layer.convert("RGB").getcolors(maxcolors=1 << 20) or []}
    assert expected in colours, "the accent colour is not in the layer"


def test_a_leader_line_stops_at_the_mark_rather_than_crossing_it(
    channel: ChannelConfig, tmp_path: Path
) -> None:
    """Regression: the line used to run to the mark's centre.

    That drew a stroke straight across whatever was being highlighted. It was
    obvious on sight and invisible to every check that only counted marks, so
    this asserts the interior stays clear of the leader.
    """
    target = SourceRect(x=0.35, y=0.35, width=0.3, height=0.3)
    annotation = Annotation(target=target, label="Centre", shape=MarkShape.RECTANGLE, number=1)
    destination = tmp_path / "leader.png"
    [placement] = render_annotation_layer(
        [annotation],
        channel.brand,
        source_width=640,
        source_height=480,
        frame_width=1920,
        frame_height=1080,
        destination=destination,
    )

    with Image.open(destination) as layer:
        alpha = layer.getchannel("A")
        # Sample well inside the mark, clear of its own outline.
        inset_x = placement.x + placement.width // 4
        inset_y = placement.y + placement.height // 4
        interior = [
            alpha.getpixel((inset_x + dx, inset_y + dy))
            for dx in range(-30, 31, 10)
            for dy in range(-30, 31, 10)
        ]
    assert max(interior) == 0, "something is drawn inside the mark"


def test_source_display_box_rejects_degenerate_sizes() -> None:
    with pytest.raises(ValueError, match="source size"):
        source_display_box(0, 480, 1920, 1080, ShotFitMode.CONTAIN)
    with pytest.raises(ValueError, match="frame size"):
        source_display_box(640, 480, 0, 1080, ShotFitMode.CONTAIN)


# --- T07 chapter marker -------------------------------------------------------


def test_the_chapter_marker_stacks_number_title_and_subtitle(
    channel: ChannelConfig,
) -> None:
    result = T.chapter_marker(
        channel.brand,
        title="World design as argument",
        span=SPAN,
        number=2,
        subtitle="How layout carries a theme",
    )
    identifiers = [o.overlay_id for o in result.overlays]
    assert "chapter-number" in identifiers
    assert "chapter-title" in identifiers
    assert "chapter-subtitle" in identifiers
    assert errors(result) == []


def test_the_chapter_marker_works_with_only_a_title(channel: ChannelConfig) -> None:
    result = T.chapter_marker(channel.brand, title="Interlude", span=SPAN, accents=False)
    assert [o.overlay_id for o in result.overlays] == ["chapter-title"]
    assert errors(result) == []


def test_the_chapter_marker_accent_can_be_turned_off(channel: ChannelConfig) -> None:
    with_accent = T.chapter_marker(channel.brand, title="One", span=SPAN, number=1)
    without = T.chapter_marker(channel.brand, title="One", span=SPAN, number=1, accents=False)
    assert any(o.overlay_id == "chapter-rule" for o in with_accent.overlays)
    assert not any(o.overlay_id == "chapter-rule" for o in without.overlays)


def test_the_chapter_marker_duration_is_the_callers(channel: ChannelConfig) -> None:
    brief = FrameSpan(start_frame=0, duration_frames=60)
    result = T.chapter_marker(channel.brand, title="Two", span=brief, number=2)
    assert all(o.span.duration_frames == 60 for o in result.overlays)


# --- T01 editorial opening, extended ------------------------------------------


def test_the_opening_carries_pillar_release_and_source(channel: ChannelConfig) -> None:
    result = T.title_card(
        channel.brand,
        title="Why Chrono Trigger Still Feels Like an Adventure",
        span=SPAN,
        subtitle="Structure, pacing and the shape of a journey",
        pillar="Story & World Deep Dive",
        release_info="1995 · Super Famicom",
        source_label="Author's capture",
    )
    identifiers = [o.overlay_id for o in result.overlays]
    # The accent bar comes first: a graphic element above the stack, added in
    # M0.3.2 so the opening reads as a composition rather than a text block.
    assert identifiers == [
        "title-bar",
        "title-eyebrow",
        "title-title",
        "title-subtitle",
        "title-release",
        "title-source",
    ]
    assert errors(result) == []


def test_an_explicit_eyebrow_beats_the_pillar(channel: ChannelConfig) -> None:
    result = T.title_card(channel.brand, title="T", span=SPAN, pillar="Pillar", eyebrow="Eyebrow")
    eyebrow = next(o for o in result.overlays if o.overlay_id.endswith("eyebrow"))
    assert (eyebrow.text or "").upper().startswith("EYEBROW")


def test_the_opening_can_sit_over_media_with_a_scrim(channel: ChannelConfig) -> None:
    """Contrast must come from something the template controls."""
    result = T.title_card(channel.brand, title="T", span=SPAN, over_media=True)
    scrim = next(o for o in result.overlays if o.overlay_id.endswith("scrim"))
    assert scrim.kind is OverlayKind.COLOR_PANEL
    assert scrim.width_fraction == 1.0
    assert scrim.height_fraction == 1.0
    assert not any(
        o.overlay_id.endswith("scrim")
        for o in T.title_card(channel.brand, title="T", span=SPAN).overlays
    )


# --- layout stress ------------------------------------------------------------


@pytest.mark.parametrize(
    "title",
    [LONG_ENGLISH_TITLE, LONG_JAPANESE_TITLE, MIXED_TITLE],
    ids=["long-english", "long-japanese", "mixed-script"],
)
def test_a_long_title_never_collides_with_what_is_below_it(
    title: str, channel: ChannelConfig
) -> None:
    """The M0.3 defect, re-asserted for the M0.3.2 bottom-anchored opening.

    The stack moved from centre-anchored to bottom-anchored and the type grew
    55%, so the arithmetic that proves non-collision had to be re-derived
    rather than relaxed. A bottom-anchored overlay is placed by its own bottom
    edge, which is exactly the subtlety that drew the eyebrow through the title
    while this was being built.
    """
    result = T.title_card(
        channel.brand,
        title=title,
        span=SPAN,
        subtitle="Structure, pacing and the shape of a journey",
        pillar="Story & World Deep Dive",
    )
    roles = {
        "title-eyebrow": TypeRole.LABEL,
        "title-title": TypeRole.TITLE,
        "title-subtitle": TypeRole.SUBTITLE,
    }
    safe_bottom = 1080 - round(1080 * 0.05)

    boxes: dict[str, tuple[float, float]] = {}
    for overlay in result.overlays:
        if overlay.overlay_id not in roles or overlay.text is None:
            continue
        metrics = measure_role(
            channel.brand,
            roles[overlay.overlay_id],
            overlay.text,
            frame_width=1920,
            frame_height=1080,
            max_width_fraction=overlay.style.max_width_fraction,
        )
        bottom = safe_bottom + overlay.offset_y_px
        boxes[overlay.overlay_id] = (bottom - metrics.height, bottom)

    assert len(boxes) == 3, boxes
    ordered = [boxes["title-eyebrow"], boxes["title-title"], boxes["title-subtitle"]]
    for upper, lower in pairwise(ordered):
        assert upper[1] <= lower[0] + 1, f"{upper} overlaps {lower} for {title!r}"

    # And the whole stack stays inside the frame.
    assert ordered[0][0] >= 0, f"the stack runs off the top for {title!r}"


def test_a_long_quotation_wraps_without_an_error(channel: ChannelConfig) -> None:
    long_quote = (
        "We wanted the world to feel continuous rather than stitched together, "
        "so the map had to carry the story even when nobody was speaking."
    )
    result = T.quote_card(
        channel.brand, quote=long_quote, attribution="Takashi Tokita", span=LONG_SPAN
    )
    assert errors(result) == []


def test_a_japanese_quotation_keeps_the_serif(channel: ChannelConfig) -> None:
    result = T.quote_card(
        channel.brand,
        quote="世界が途切れずに続いていると感じてほしかった。",
        attribution="時田貴司",
        span=LONG_SPAN,
    )
    quote = next(o for o in result.overlays if o.overlay_id.endswith("-text"))
    assert quote.style.font_family == "IBM Plex Serif"
    assert quote.style.japanese_font_family == "Noto Serif JP"
    assert errors(result) == []


def test_captions_and_a_lower_third_do_not_occupy_the_same_band(
    channel: ChannelConfig,
) -> None:
    """Both appear at once in a real edit, so they must not overlap."""
    from polymation.branding.templates import caption_style

    caption = caption_style(channel.brand)
    lower = T.lower_third(channel.brand, primary="Chrono Trigger (1995)", span=SPAN)
    primary = next(o for o in lower.overlays if o.overlay_id.endswith("-primary"))
    # The lower third is lifted clear of the caption band; captions sit at the
    # bottom of the safe area with no offset.
    assert primary.offset_y_px <= -150
    assert caption.font_size_px > 0


def test_every_showcase_card_is_free_of_legibility_errors(
    showcase_cards: list[ShowcaseCard],
) -> None:
    for card in showcase_cards:
        assert errors(card.result) == [], f"{card.name}: {card.result.to_dict()}"


def test_every_showcase_card_is_free_of_warnings_too(
    showcase_cards: list[ShowcaseCard],
) -> None:
    """Sample content should be exemplary, not merely permissible.

    A warning here means the *sample* is wrong — too long for its span, or on a
    colour that measures under target — and the fix is the content or the span,
    not a weaker threshold.
    """
    for card in showcase_cards:
        assert warnings(card.result) == [], f"{card.name}: {warnings(card.result)}"


def test_every_card_renders_with_its_text_inside_the_safe_area(
    channel: ChannelConfig, showcase_cards: list[ShowcaseCard], tmp_path: Path
) -> None:
    from polymation.branding.showcase import _showcase_timeline
    from polymation.rendering.overlays import render_overlay

    timeline = _showcase_timeline(FINAL_PROFILE)
    area = safe_area(FINAL_PROFILE.width, FINAL_PROFILE.height, timeline.safe_area_inset)

    for card in showcase_cards:
        for overlay in card.result.overlays:
            if not overlay.is_text:
                continue
            placed = render_overlay(
                overlay,
                timeline,
                FINAL_PROFILE,
                channel.brand,
                work_dir=tmp_path / card.name,
                image_paths=card.image_paths,
            )
            assert area.contains(placed.x, placed.y, placed.image.width, placed.image.height), (
                f"{card.name}/{overlay.overlay_id} at ({placed.x},{placed.y}) escapes the safe area"
            )


@pytest.mark.parametrize("profile", [FINAL_PROFILE, PREVIEW_PROFILE], ids=["final", "preview"])
def test_every_card_renders_at_the_profile_resolution(
    profile: object, channel: ChannelConfig, showcase_cards: list[ShowcaseCard], tmp_path: Path
) -> None:
    for card in showcase_cards:
        destination = render_card(
            channel.brand,
            card,
            tmp_path / f"{card.name}.png",
            profile=profile,  # type: ignore[arg-type]
        )
        with Image.open(destination) as image:
            assert image.size == (profile.width, profile.height)  # type: ignore[attr-defined]


def test_a_rendered_card_is_never_a_flat_fill(
    channel: ChannelConfig, showcase_cards: list[ShowcaseCard], tmp_path: Path
) -> None:
    """Decoded-pixel evidence that each card drew something."""
    for card in showcase_cards:
        destination = render_card(channel.brand, card, tmp_path / f"{card.name}.png")
        with Image.open(destination) as image:
            colours = image.convert("RGB").getcolors(maxcolors=1 << 20)
        assert colours is not None and len(colours) > 1, f"{card.name} is a flat fill"
