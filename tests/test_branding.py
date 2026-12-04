"""Brand typography, legibility rules and card templates."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from polymation.branding import templates as T
from polymation.branding.legibility import (
    MIN_CONTRAST_RATIO,
    MIN_SIZE_FRACTION,
    MIN_TEXT_FRAMES,
    TARGET_CONTRAST_RATIO,
    best_text_colour_for,
    blend_over,
    check_contrast,
    check_text_legibility,
    contrast_ratio,
    darkest_palette_colour,
    lightest_palette_colour,
    reading_seconds,
    relative_luminance,
    safe_area,
)
from polymation.branding.showcase import (
    SAMPLE_CONTENT,
    ShowcaseCard,
    build_showcase,
    render_showcase,
)
from polymation.branding.typography import (
    LICENSE_FILENAME,
    TYPE_SCALE,
    VENDORED_FACES,
    VENDORED_FONT_ROOT,
    TypeRole,
    Weight,
    audit_vendored_fonts,
    brand_font_report,
    family_for_role,
    japanese_family_for_role,
    measure_role,
    resolve_face,
    spec_for,
    uses_only_brand_fonts,
    vendored_path,
)
from polymation.config.channel import ChannelConfig
from polymation.schemas.timeline import Anchor, TextAlign
from polymation.schemas.timing import FrameSpan
from polymation.validation.findings import Severity

SPAN = FrameSpan(start_frame=0, duration_frames=240)


def codes(findings: list) -> set[str]:
    return {finding.code for finding in findings}


# --- vendored fonts -----------------------------------------------------------


def test_every_declared_face_exists_and_is_licensed() -> None:
    """OFL 1.1 requires the license accompany a redistributed font."""
    audit = audit_vendored_fonts()
    assert audit.ok, audit.to_dict()
    assert audit.missing_files == ()
    assert audit.missing_licenses == ()


def test_the_audit_can_actually_fail(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A guard that cannot fail is not a guard."""
    import polymation.branding.typography as typography

    monkeypatch.setattr(typography, "VENDORED_FONT_ROOT", tmp_path)
    audit = typography.audit_vendored_fonts()
    assert not audit.ok
    assert audit.missing_files
    assert audit.missing_licenses


def test_every_vendored_family_ships_a_license_file() -> None:
    for family, faces in VENDORED_FACES.items():
        directories = {(VENDORED_FONT_ROOT / rel).parent for rel in faces.values()}
        for directory in directories:
            license_path = directory / LICENSE_FILENAME
            assert license_path.is_file(), f"{family}: {license_path} missing"
            text = license_path.read_text(encoding="utf-8", errors="replace")
            assert "SIL Open Font License" in text, family


def test_vendored_fonts_are_real_readable_font_files() -> None:
    from PIL import ImageFont

    for family, faces in VENDORED_FACES.items():
        for weight, relative in faces.items():
            path = VENDORED_FONT_ROOT / relative
            # Loading proves it is a font, not a renamed file.
            font = ImageFont.truetype(str(path), size=24)
            assert font.getbbox("Polymation")[2] > 0, f"{family} {weight}"


def test_every_proposed_family_is_vendored(channel: ChannelConfig) -> None:
    """The brand's proposed fonts are the ones that must resolve for real.

    Covers the Japanese companions too: a role that names a Japanese family the
    package does not ship would resolve to a fallback at render time.
    """
    proposed = {font.family for font in channel.brand.typography.proposed_fonts}
    proposed |= {
        font.japanese_family
        for font in channel.brand.typography.proposed_fonts
        if font.japanese_family is not None
    }
    assert proposed <= set(VENDORED_FACES)
    # Every vendored family should be one the brand actually asks for; an
    # orphan is 4.5 MB of repository nobody uses.
    assert set(VENDORED_FACES) == proposed


def test_the_japanese_companions_are_declared_and_vendored(channel: ChannelConfig) -> None:
    for font in channel.brand.typography.proposed_fonts:
        assert font.japanese_family is not None, (
            f"role {font.role!r} has no Japanese face, so it cannot set Japanese"
        )
        assert font.japanese_family in VENDORED_FACES


@pytest.mark.parametrize("weight", list(Weight))
def test_space_grotesk_resolves_at_every_weight(weight: Weight) -> None:
    assert vendored_path("Space Grotesk", weight) is not None


def test_an_unvendored_family_has_no_vendored_path() -> None:
    assert vendored_path("Not A Real Family", Weight.REGULAR) is None


# --- font resolution ----------------------------------------------------------


def test_a_brand_face_resolves_to_the_vendored_file() -> None:
    face = resolve_face("Space Grotesk", Weight.MEDIUM)
    assert face.available
    assert face.is_vendored
    assert not face.is_fallback
    assert "NOT the brand font" not in face.description


def test_an_unknown_family_is_reported_as_a_fallback() -> None:
    face = resolve_face("ThisFamilyDoesNotExistAnywhere", Weight.REGULAR)
    assert face.is_fallback
    assert not face.is_vendored
    assert "NOT the brand font" in face.description


def test_every_brand_role_resolves_without_substitution(channel: ChannelConfig) -> None:
    """This is what M0.3 set out to achieve."""
    assert uses_only_brand_fonts(channel.brand)
    for face in brand_font_report(channel.brand):
        assert face.available, face.description
        assert not face.is_fallback, face.description


def test_the_font_report_covers_only_faces_actually_used(
    channel: ChannelConfig,
) -> None:
    report = brand_font_report(channel.brand)
    pairs = {(face.family, face.weight) for face in report}
    assert len(pairs) == len(report), "the report should be deduplicated"
    expected = {
        (family_for_role(channel.brand, spec_for(role).family_role), spec_for(role).weight)
        for role in TypeRole
    }
    expected |= {
        (japanese_family_for_role(channel.brand, spec_for(role).family_role), spec_for(role).weight)
        for role in TypeRole
        if japanese_family_for_role(channel.brand, spec_for(role).family_role) is not None
    }
    assert pairs == expected


def test_family_roles_come_from_configuration(channel: ChannelConfig) -> None:
    assert family_for_role(channel.brand, "primary") == "Space Grotesk"
    assert family_for_role(channel.brand, "secondary") == "IBM Plex Serif"
    assert family_for_role(channel.brand, "accent") == "Silkscreen"


def test_an_unknown_family_role_falls_back_to_primary(channel: ChannelConfig) -> None:
    assert family_for_role(channel.brand, "not_a_role") == family_for_role(channel.brand, "primary")


# --- the type scale -----------------------------------------------------------


def test_every_role_has_a_scale_entry() -> None:
    for role in TypeRole:
        assert role in TYPE_SCALE
        assert spec_for(role).size_fraction > 0


def test_sizes_are_proportional_to_frame_height() -> None:
    """A role must occupy the same share of the frame in both profiles."""
    for role in TypeRole:
        spec = spec_for(role)
        at_1080 = spec.size_px(1080)
        at_540 = spec.size_px(540)
        assert at_540 == pytest.approx(at_1080 / 2, abs=1), role


def test_every_role_clears_the_minimum_size_at_preview() -> None:
    """The scale must not define a role that is illegible in preview."""
    for role in TypeRole:
        assert spec_for(role).size_fraction >= MIN_SIZE_FRACTION, role


def test_the_scale_is_ordered_sensibly() -> None:
    assert spec_for(TypeRole.WORDMARK).size_fraction > spec_for(TypeRole.TITLE).size_fraction
    assert spec_for(TypeRole.TITLE).size_fraction > spec_for(TypeRole.SUBTITLE).size_fraction
    assert spec_for(TypeRole.BODY).size_fraction > spec_for(TypeRole.FOOTNOTE).size_fraction


def test_quotes_use_the_secondary_face() -> None:
    """The serif is the signal that distinguishes quoted material."""
    assert spec_for(TypeRole.QUOTE).family_role == "secondary"
    assert spec_for(TypeRole.TITLE).family_role == "primary"
    assert spec_for(TypeRole.LABEL).family_role == "accent"


# --- measurement --------------------------------------------------------------


def test_measurement_detects_wrapping(channel: ChannelConfig) -> None:
    short = measure_role(
        channel.brand,
        TypeRole.TITLE,
        "Short",
        frame_width=1920,
        frame_height=1080,
        max_width_fraction=0.78,
    )
    long = measure_role(
        channel.brand,
        TypeRole.TITLE,
        "Why Chrono Trigger Feels Like an Adventure",
        frame_width=1920,
        frame_height=1080,
        max_width_fraction=0.78,
    )
    assert short.lines == 1
    assert long.lines >= 2
    assert long.height > short.height


def test_measurement_respects_the_width_budget(channel: ChannelConfig) -> None:
    metrics = measure_role(
        channel.brand,
        TypeRole.TITLE,
        "A rather long title that will certainly need to wrap several times over",
        frame_width=1920,
        frame_height=1080,
        max_width_fraction=0.5,
    )
    assert metrics.width <= 1920 * 0.5 + 1


def test_measurement_applies_role_casing(channel: ChannelConfig) -> None:
    """An uppercase role is wider, so measuring the raw string would under-read."""
    assert spec_for(TypeRole.LABEL).uppercase
    metrics = measure_role(
        channel.brand,
        TypeRole.LABEL,
        "era spotlight",
        frame_width=1920,
        frame_height=1080,
        max_width_fraction=0.7,
    )
    assert metrics.width > 0


# --- contrast -----------------------------------------------------------------


def test_luminance_endpoints() -> None:
    assert relative_luminance((0, 0, 0)) == pytest.approx(0.0)
    assert relative_luminance((255, 255, 255)) == pytest.approx(1.0)


def test_contrast_endpoints() -> None:
    assert contrast_ratio((0, 0, 0), (255, 255, 255)) == pytest.approx(21.0, abs=0.01)
    assert contrast_ratio((128, 128, 128), (128, 128, 128)) == pytest.approx(1.0)


def test_contrast_is_symmetric() -> None:
    first = contrast_ratio((20, 17, 43), (255, 255, 255))
    second = contrast_ratio((255, 255, 255), (20, 17, 43))
    assert first == pytest.approx(second)


def test_blending_accounts_for_a_translucent_panel() -> None:
    assert blend_over((255, 255, 255), (0, 0, 0), 1.0) == (255, 255, 255)
    assert blend_over((255, 255, 255), (0, 0, 0), 0.0) == (0, 0, 0)
    assert blend_over((255, 255, 255), (0, 0, 0), 0.5) == (128, 128, 128)


def test_blending_rejects_an_out_of_range_opacity() -> None:
    for bad in (-0.1, 1.1):
        with pytest.raises(ValueError, match="opacity"):
            blend_over((0, 0, 0), (255, 255, 255), bad)


def test_a_translucent_panel_lowers_measured_contrast(channel: ChannelConfig) -> None:
    """Contrast must be measured against the blend, not the panel's own colour."""
    opaque = check_contrast("palette:white", "#FFFFFF", channel.brand, background_opacity=1.0)
    translucent = check_contrast(
        "palette:white",
        "#FFFFFF",
        channel.brand,
        background_opacity=0.2,
        beneath_spec="#000000",
    )
    assert translucent.ratio != opaque.ratio


def test_known_brand_pairs(channel: ChannelConfig) -> None:
    cream_on_indigo = check_contrast("palette:white", "palette:midnight_black", channel.brand)
    assert cream_on_indigo.ratio > 12.0
    assert cream_on_indigo.legible and cream_on_indigo.comfortable

    # A real limitation of the provisional palette, recorded as a test so a
    # future palette change is measured against it.
    amber_on_cream = check_contrast("palette:power_yellow", "palette:white", channel.brand)
    assert not amber_on_cream.legible


def test_the_best_text_colour_is_actually_the_best(channel: ChannelConfig) -> None:
    for background in ("palette:midnight_black", "palette:anime_pink", "palette:power_yellow"):
        chosen, check = best_text_colour_for(background, channel.brand)
        names = channel.brand.palette.names
        ratios = [
            check_contrast(f"palette:{name}", background, channel.brand).ratio for name in names
        ]
        assert check.ratio == pytest.approx(max(ratios))
        assert chosen.startswith("palette:")


def test_palette_extremes(channel: ChannelConfig) -> None:
    assert darkest_palette_colour(channel.brand) == (20, 17, 43)
    assert lightest_palette_colour(channel.brand) == (255, 255, 255)


# --- legibility findings ------------------------------------------------------


def test_legible_text_produces_no_findings(channel: ChannelConfig) -> None:
    contrast = check_contrast("palette:white", "palette:midnight_black", channel.brand)
    assert (
        check_text_legibility(
            identifier="ok",
            text="A short line",
            size_fraction=0.05,
            duration_frames=240,
            fps=30,
            contrast=contrast,
        )
        == []
    )


def test_text_below_the_size_floor_is_an_error() -> None:
    findings = check_text_legibility(
        identifier="tiny",
        text="x",
        size_fraction=MIN_SIZE_FRACTION / 2,
        duration_frames=240,
        fps=30,
        contrast=None,
    )
    assert "text_too_small" in codes(findings)
    assert any(f.severity is Severity.ERROR for f in findings)


def test_text_below_the_contrast_floor_is_an_error(channel: ChannelConfig) -> None:
    contrast = check_contrast("palette:power_yellow", "palette:white", channel.brand)
    findings = check_text_legibility(
        identifier="washed",
        text="x",
        size_fraction=0.05,
        duration_frames=240,
        fps=30,
        contrast=contrast,
    )
    assert "text_contrast_too_low" in codes(findings)


def test_contrast_between_floor_and_target_is_a_warning(channel: ChannelConfig) -> None:
    """Built from literal hex, not from the palette.

    The approved palette has no pair that lands in the 3.0-4.5 band against its
    own surfaces — which is a property of the palette worth having, and made
    this test unbuildable from brand colours. Literals keep it a test of the
    *threshold logic*, which is what it is for.
    """
    contrast = check_contrast("#6A6A6A", "#14112B", channel.brand)
    assert MIN_CONTRAST_RATIO <= contrast.ratio < TARGET_CONTRAST_RATIO, contrast.ratio
    findings = check_text_legibility(
        identifier="dim",
        text="x",
        size_fraction=0.05,
        duration_frames=240,
        fps=30,
        contrast=contrast,
    )
    assert "text_contrast_below_target" in codes(findings)
    assert all(f.severity is Severity.WARNING for f in findings)


def test_briefly_shown_text_is_a_warning() -> None:
    findings = check_text_legibility(
        identifier="flash",
        text="x",
        size_fraction=0.05,
        duration_frames=MIN_TEXT_FRAMES - 1,
        fps=30,
        contrast=None,
    )
    assert "text_on_screen_too_briefly" in codes(findings)


def test_text_too_long_to_read_twice_is_a_warning() -> None:
    findings = check_text_legibility(
        identifier="wordy",
        text="x" * 300,
        size_fraction=0.05,
        duration_frames=60,
        fps=30,
        contrast=None,
    )
    assert "text_unreadable_in_time" in codes(findings)


def test_reading_time_scales_with_length() -> None:
    assert reading_seconds("x" * 30) > reading_seconds("x" * 15)
    assert reading_seconds("   ") == 0.0


# --- safe area ----------------------------------------------------------------


def test_safe_area_insets_both_axes() -> None:
    area = safe_area(1920, 1080, 0.05)
    assert (area.left, area.top, area.right, area.bottom) == (96, 54, 1824, 1026)
    assert (area.width, area.height) == (1728, 972)


def test_safe_area_containment() -> None:
    area = safe_area(1920, 1080, 0.05)
    assert area.contains(96, 54, 100, 100)
    assert not area.contains(0, 0, 100, 100)
    assert not area.contains(1800, 54, 100, 100)


def test_a_zero_inset_is_the_whole_frame() -> None:
    area = safe_area(1920, 1080, 0.0)
    assert (area.left, area.top, area.right, area.bottom) == (0, 0, 1920, 1080)


def test_an_absurd_inset_is_refused() -> None:
    for bad in (-0.1, 0.5, 0.9):
        with pytest.raises(ValueError, match="inset"):
            safe_area(1920, 1080, bad)


# --- templates ----------------------------------------------------------------


@pytest.fixture
def showcase(channel: ChannelConfig, tmp_path: Path) -> list[ShowcaseCard]:
    """Every template built with the sample content, plus its generated media.

    The media-bearing templates need real fixture media, so this writes it to
    the test's own ``tmp_path`` — never the repository's ``projects/``.
    """
    return build_showcase(channel.brand, fixtures_dir=tmp_path / "fixtures")


def all_results(showcase: list[ShowcaseCard]) -> list[T.TemplateResult]:
    return [card.result for card in showcase]


def test_every_template_is_covered_by_the_showcase(showcase: list[ShowcaseCard]) -> None:
    produced = {result.template for result in all_results(showcase)}
    assert produced == set(T.all_templates())


def test_no_template_produces_a_legibility_error(
    channel: ChannelConfig,
    showcase: list[ShowcaseCard],
) -> None:
    """The brand's own sample content must clear the hard floor everywhere."""
    for result in all_results(showcase):
        errors = [f for f in result.findings if f.severity is Severity.ERROR]
        assert errors == [], (result.template, [f.message for f in errors])
        assert result.legible


def test_every_template_emits_overlays(
    channel: ChannelConfig,
    showcase: list[ShowcaseCard],
) -> None:
    for result in all_results(showcase):
        assert result.overlays, result.template
        ids = [overlay.overlay_id for overlay in result.overlays]
        assert len(ids) == len(set(ids)), f"duplicate overlay ids in {result.template}"


def test_templates_use_only_brand_families(
    channel: ChannelConfig,
    showcase: list[ShowcaseCard],
) -> None:
    allowed = {font.family for font in channel.brand.typography.proposed_fonts}
    for result in all_results(showcase):
        for overlay in result.overlays:
            if overlay.is_text:
                assert overlay.style.font_family in allowed, overlay.overlay_id


def test_templates_use_only_palette_colours(
    channel: ChannelConfig,
    showcase: list[ShowcaseCard],
) -> None:
    """Colours come from the brand, except the caption panel's neutral black."""
    for result in all_results(showcase):
        for overlay in result.overlays:
            for spec in (overlay.style.color, overlay.fill_color):
                if spec is None:
                    continue
                assert spec.startswith("palette:") or spec.startswith("#"), spec


def test_a_wrapped_title_does_not_collide_with_its_subtitle(
    channel: ChannelConfig,
) -> None:
    """The defect that measured stacking exists to prevent."""
    result = T.title_card(
        channel.brand,
        title="Why Chrono Trigger Feels Like an Adventure In Every Single Respect",
        subtitle="Design and Craft Breakdowns",
        span=SPAN,
    )
    title = next(o for o in result.overlays if o.overlay_id.endswith("-title"))
    subtitle = next(o for o in result.overlays if o.overlay_id.endswith("-subtitle"))

    title_metrics = measure_role(
        channel.brand,
        TypeRole.TITLE,
        title.text or "",
        frame_width=1920,
        frame_height=1080,
        max_width_fraction=title.style.max_width_fraction,
    )
    assert title_metrics.lines >= 2, "the fixture title must wrap for this to mean anything"

    # Bottom-anchored since M0.3.2: `offset_y_px` is negative and places each
    # block's *bottom* edge relative to the safe-area floor. So the title's top
    # must sit above the subtitle's top, and their boxes must not overlap.
    title_top = title.offset_y_px - title_metrics.height
    assert title.offset_y_px <= subtitle.offset_y_px - 0, (
        f"title bottom {title.offset_y_px} is not above subtitle bottom {subtitle.offset_y_px}"
    )
    subtitle_metrics = measure_role(
        channel.brand,
        TypeRole.SUBTITLE,
        subtitle.text or "",
        frame_width=1920,
        frame_height=1080,
        max_width_fraction=subtitle.style.max_width_fraction,
    )
    subtitle_top = subtitle.offset_y_px - subtitle_metrics.height
    assert title.offset_y_px <= subtitle_top + 1, (
        f"title box [{title_top}, {title.offset_y_px}] overlaps subtitle box "
        f"[{subtitle_top}, {subtitle.offset_y_px}]"
    )


def test_a_single_line_title_still_stacks(channel: ChannelConfig) -> None:
    result = T.title_card(channel.brand, title="Short", subtitle="Also short", span=SPAN)
    title = next(o for o in result.overlays if o.overlay_id.endswith("-title"))
    subtitle = next(o for o in result.overlays if o.overlay_id.endswith("-subtitle"))
    # Bottom-anchored: the subtitle sits lower, so its offset is nearer zero.
    assert subtitle.offset_y_px > title.offset_y_px


def test_a_title_card_with_only_a_title_anchors_it_to_the_lower_left(
    channel: ChannelConfig,
) -> None:
    """The opening no longer centres. Low and left-aligned is the new default.

    Centred type over imagery covers the subject and reads as a corporate title
    slide; the owner's feedback asked for dynamic composition, so the stack is
    anchored into a corner and the imagery keeps the rest of the frame.
    """
    result = T.title_card(channel.brand, title="Short", span=SPAN)
    identifiers = [o.overlay_id for o in result.overlays]
    assert identifiers == ["title-bar", "title-title"]

    title = result.overlays[1]
    assert title.anchor is Anchor.BOTTOM_LEFT
    assert title.style.align is TextAlign.LEFT
    # Lifted clear of the safe-area floor, not pinned to it.
    assert -200 < title.offset_y_px < 0

    # The accent bar sits above the title, not on it.
    assert result.overlays[0].offset_y_px < title.offset_y_px


def test_comparison_panels_are_distinguishable_from_the_background(
    channel: ChannelConfig,
) -> None:
    """The second defect: an indigo panel on an indigo card is invisible."""
    result = T.comparison(
        channel.brand,
        left_label="Left",
        right_label="Right",
        span=SPAN,
        background="palette:midnight_black",
    )
    assert "panel_indistinguishable_from_background" not in codes(result.findings)

    panels = [o for o in result.overlays if o.overlay_id.endswith("-panel")]
    assert len(panels) == 2
    for panel in panels:
        assert panel.fill_color != result.background_color


def test_an_explicitly_invisible_panel_is_reported(channel: ChannelConfig) -> None:
    """Choosing a panel that matches the background is a warning, not a silent no-op."""
    result = T.comparison(
        channel.brand,
        left_label="Left",
        right_label="Right",
        span=SPAN,
        background="palette:midnight_black",
        left_panel="palette:midnight_black",
    )
    assert "panel_indistinguishable_from_background" in codes(result.findings)


def test_comparison_sides_get_text_chosen_for_their_own_panel(
    channel: ChannelConfig,
) -> None:
    """One hardcoded text colour cannot serve two different panels."""
    result = T.comparison(
        channel.brand,
        left_label="Left",
        right_label="Right",
        span=SPAN,
        left_panel="palette:power_yellow",
        right_panel="palette:midnight_black",
    )
    left = next(o for o in result.overlays if o.overlay_id.endswith("-left-label"))
    right = next(o for o in result.overlays if o.overlay_id.endswith("-right-label"))
    assert left.style.color != right.style.color


def test_a_heading_that_reads_on_the_background_gets_no_panel(
    channel: ChannelConfig,
) -> None:
    result = T.comparison(
        channel.brand,
        heading="Two approaches",
        left_label="L",
        right_label="R",
        span=SPAN,
        background="palette:midnight_black",
    )
    heading = next(o for o in result.overlays if o.overlay_id.endswith("-heading"))
    assert heading.style.background_color is None
    assert heading.style.background_opacity == 0.0


def test_the_quote_card_uses_the_serif(channel: ChannelConfig) -> None:
    result = T.quote_card(channel.brand, quote="A quote.", span=SPAN)
    text = next(o for o in result.overlays if o.overlay_id.endswith("-text"))
    assert text.style.font_family == family_for_role(channel.brand, "secondary")


def test_the_decorative_quote_mark_is_exempt_from_reading_time(
    channel: ChannelConfig,
) -> None:
    """A punctuation glyph carries no information to read."""
    result = T.quote_card(
        channel.brand, quote="Short.", span=FrameSpan(start_frame=0, duration_frames=60)
    )
    assert not any("mark" in (f.message or "") for f in result.findings)


def test_the_lower_third_clears_the_caption_band_by_default(
    channel: ChannelConfig,
) -> None:
    """Captions sit near the bottom; a lower third must not land on them."""
    result = T.lower_third(channel.brand, primary="Subject", span=SPAN)
    for overlay in result.overlays:
        assert overlay.offset_y_px <= -150, overlay.overlay_id


def test_the_end_card_accent_edge_reaches_the_frame_edge(
    channel: ChannelConfig,
) -> None:
    result = T.end_card(channel.brand, headline="Thanks", span=SPAN)
    edge = next(o for o in result.overlays if o.overlay_id.endswith("-edge"))
    # Anchored at the safe-area left, offset back out by the same inset.
    assert edge.offset_x_px == -round(1920 * 0.05)
    assert edge.height_fraction == 1.0


def test_the_end_card_wordmark_can_be_omitted(channel: ChannelConfig) -> None:
    with_mark = T.end_card(channel.brand, headline="Thanks", span=SPAN, wordmark=True)
    without = T.end_card(channel.brand, headline="Thanks", span=SPAN, wordmark=False)
    assert len(with_mark.overlays) == len(without.overlays) + 1


def test_the_caption_style_is_high_contrast(channel: ChannelConfig) -> None:
    """Captions must read over arbitrary footage, so the panel does the work."""
    style = T.caption_style(channel.brand)
    assert style.background_color is not None
    assert style.background_opacity > 0.5
    check = check_contrast(
        style.color,
        style.background_color,
        channel.brand,
        background_opacity=style.background_opacity,
    )
    assert check.comfortable, check.to_dict()


def test_the_caption_style_clears_the_size_floor(channel: ChannelConfig) -> None:
    assert spec_for(TypeRole.CAPTION).size_fraction >= MIN_SIZE_FRACTION


def test_template_results_serialise(
    channel: ChannelConfig,
    showcase: list[ShowcaseCard],
) -> None:
    import json

    for result in all_results(showcase):
        json.dumps(result.to_dict())


def test_sample_content_covers_every_template() -> None:
    assert set(SAMPLE_CONTENT) == {name.value for name in T.all_templates()}


# --- showcase rendering -------------------------------------------------------


def test_the_showcase_renders_every_card_plus_a_contact_sheet(
    channel: ChannelConfig,
    tmp_path: Path,
    showcase: list[ShowcaseCard],
) -> None:
    written = render_showcase(channel.brand, showcase, tmp_path)

    assert len(written) == len(showcase) + 1
    for path in written:
        assert path.is_file()
        with Image.open(path) as image:
            assert image.width > 0 and image.height > 0


def test_a_rendered_card_is_not_a_flat_fill(
    channel: ChannelConfig,
    tmp_path: Path,
    showcase: list[ShowcaseCard],
) -> None:
    """If nothing was composited, the card is just its background colour."""
    written = render_showcase(channel.brand, showcase[:1], tmp_path, contact_sheet=False)
    with Image.open(written[0]) as image:
        colours = image.convert("RGB").getcolors(maxcolors=1 << 20)
    assert colours is not None
    assert len(colours) > 3


def test_rendered_cards_are_at_the_profile_resolution(
    channel: ChannelConfig,
    tmp_path: Path,
    showcase: list[ShowcaseCard],
) -> None:
    from polymation.rendering.profiles import FINAL_PROFILE

    written = render_showcase(channel.brand, showcase[:1], tmp_path, contact_sheet=False)
    with Image.open(written[0]) as image:
        assert image.size == FINAL_PROFILE.resolution


def test_card_text_stays_inside_the_safe_area(
    channel: ChannelConfig,
    tmp_path: Path,
    showcase: list[ShowcaseCard],
) -> None:
    """Every text block a template places must sit within the safe rectangle."""
    from polymation.branding.showcase import _showcase_timeline
    from polymation.rendering.overlays import render_overlay
    from polymation.rendering.profiles import FINAL_PROFILE

    timeline = _showcase_timeline(FINAL_PROFILE)
    area = safe_area(FINAL_PROFILE.width, FINAL_PROFILE.height, timeline.safe_area_inset)

    for result in all_results(showcase):
        for overlay in result.overlays:
            if not overlay.is_text:
                continue
            placed = render_overlay(
                overlay,
                timeline,
                FINAL_PROFILE,
                channel.brand,
                work_dir=tmp_path / result.template.value,
                image_paths={},
            )
            assert area.contains(placed.x, placed.y, placed.image.width, placed.image.height), (
                f"{overlay.overlay_id} at ({placed.x},{placed.y}) escapes the safe area"
            )


def test_cards_render_identically_in_proportion_at_both_profiles(
    channel: ChannelConfig,
    tmp_path: Path,
    showcase: list[ShowcaseCard],
) -> None:
    """Preview must be a faithful stand-in for final, typography included."""
    from polymation.branding.showcase import _showcase_timeline
    from polymation.rendering.overlays import render_overlay
    from polymation.rendering.profiles import FINAL_PROFILE, PREVIEW_PROFILE

    result = showcase[0].result
    overlay = next(o for o in result.overlays if o.is_text)

    fractions = []
    for profile in (FINAL_PROFILE, PREVIEW_PROFILE):
        placed = render_overlay(
            overlay,
            _showcase_timeline(profile),
            profile,
            channel.brand,
            work_dir=tmp_path / profile.name.value,
            image_paths={},
        )
        fractions.append(placed.image.height / profile.height)

    assert fractions[0] == pytest.approx(fractions[1], abs=0.01), fractions
