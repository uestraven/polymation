"""The M0.3.2 brand: approved values, colour roles, imagery, specimen readiness.

Three things worth testing here that were not testable before.

The **approved values** must be exactly what the owner approved — a palette that
drifts by one digit is a different brand — and the previous palette must still
load, or older renders stop being reproducible.

**Colour roles** replaced hardcoded colour names, so the thing to pin is that no
module names a brand colour any more. That is a property of the whole source
tree, and a test can check it directly.

**Specimen readiness** is the honest centre of the milestone: it must report
blocked while imagery is missing, and must not be satisfiable by material whose
rights nobody has approved.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from polymation.branding import templates as T
from polymation.branding.legibility import (
    TARGET_CONTRAST_RATIO,
    check_contrast,
    guaranteed_contrast_over_veil,
)
from polymation.branding.showcase import ShowcaseCard, render_card
from polymation.branding.specimen import (
    SPECIMEN_INPUTS,
    InputKind,
    check_readiness,
)
from polymation.branding.surfaces import (
    ACCENT_ROLES,
    SURFACE_ROLES,
    Surface,
    accent_cycle,
    scheme_for,
)
from polymation.branding.typography import TYPE_SCALE, TypeRole
from polymation.config.channel import COLOR_ROLES, ChannelConfig, load_channel_config
from polymation.config.paths import Workspace
from polymation.rendering.text import GRADIENT_EASE, render_color_panel
from polymation.schemas.assets import AssetCategory, AssetCollection, AssetType
from polymation.schemas.base import utc_now
from polymation.schemas.rights import (
    ReviewStatus,
    RightsBasis,
    RightsLedger,
    RightsRecord,
)
from polymation.schemas.timeline import GradientDirection, OverlayKind
from polymation.schemas.timing import FrameSpan

SPAN = FrameSpan(start_frame=0, duration_frames=300)

#: The palette exactly as the owner approved it. Written out so a drift of one
#: digit fails rather than renders.
APPROVED_PALETTE = {
    "arcade_purple": "#8155F5",
    "electric_cyan": "#28DEF4",
    "anime_pink": "#FF4F92",
    "power_yellow": "#FFD447",
    "midnight_black": "#14112B",
}
APPROVED_TAGLINE = "Games • Anime • Nerd Culture"

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


# --- the approved brand -------------------------------------------------------


def test_the_approved_palette_is_implemented_exactly(channel: ChannelConfig) -> None:
    for name, value in APPROVED_PALETTE.items():
        assert channel.brand.palette.get(name) == value, name


def test_white_is_available_as_a_neutral_text_colour(channel: ChannelConfig) -> None:
    """The approval permits it; the brand uses it for primary text."""
    assert channel.brand.palette.get("white") == "#FFFFFF"
    assert channel.brand.role("text_primary") == "palette:white"


def test_no_colour_was_silently_added_or_dropped(channel: ChannelConfig) -> None:
    assert set(channel.brand.palette.names) == set(APPROVED_PALETTE) | {"white"}


def test_the_approved_tagline_is_implemented(channel: ChannelConfig) -> None:
    assert channel.brand.tagline == APPROVED_TAGLINE


def test_the_previous_direction_is_superseded_but_reproducible(
    workspace: Workspace,
) -> None:
    """The old palette must still load, or old renders stop being reproducible."""
    classic = load_channel_config(workspace, "polymation-classic").brand
    assert classic.deprecated is True
    assert classic.deprecation_note
    assert classic.palette.get("deep_indigo") == "#191D38"
    assert classic.tagline != APPROVED_TAGLINE
    # And it still fills every role, so it renders rather than merely parsing.
    for role in COLOR_ROLES:
        assert classic.role_hex(role).startswith("#")


def test_the_active_brand_is_not_deprecated(channel: ChannelConfig) -> None:
    assert channel.brand.deprecated is False


# --- colour roles -------------------------------------------------------------


def test_every_role_is_filled_and_points_at_a_real_colour(
    channel: ChannelConfig,
) -> None:
    for role in COLOR_ROLES:
        colour = channel.brand.color_roles[role]
        assert colour in channel.brand.palette.colors
        assert channel.brand.role(role) == f"palette:{colour}"


def test_a_brand_missing_a_role_is_refused(channel: ChannelConfig) -> None:
    """Validated at load, so a half-configured brand cannot reach a render."""
    payload = channel.brand.model_dump(mode="json")
    del payload["color_roles"]["accent_primary"]
    with pytest.raises(ValueError, match="does not fill the colour role"):
        type(channel.brand).model_validate(payload)


def test_a_role_pointing_at_a_missing_colour_is_refused(
    channel: ChannelConfig,
) -> None:
    payload = channel.brand.model_dump(mode="json")
    payload["color_roles"]["accent_primary"] = "not_a_colour"
    with pytest.raises(ValueError, match="does not define"):
        type(channel.brand).model_validate(payload)


def test_an_unknown_role_is_refused(channel: ChannelConfig) -> None:
    payload = channel.brand.model_dump(mode="json")
    payload["color_roles"]["sparkle"] = "anime_pink"
    with pytest.raises(ValueError, match="unknown colour role"):
        type(channel.brand).model_validate(payload)


def test_a_malformed_palette_value_is_refused(channel: ChannelConfig) -> None:
    payload = channel.brand.model_dump(mode="json")
    payload["palette"]["colors"]["anime_pink"] = "pink"
    with pytest.raises(ValueError, match="not a 6-digit hex"):
        type(channel.brand).model_validate(payload)


#: Colour names the schema used to declare as fields. No module may name one.
RETIRED_NAMES = ("crt_amber", "deep_indigo", "parchment_cream", "vermilion")


def _code_tokens(path: Path) -> list[tuple[int, str]]:
    """Source tokens that are neither comments nor strings.

    Checking raw lines caught the docstrings that *explain* why the old colour
    names went away, which is the opposite of the point. Tokenising means the
    test reads code and ignores prose.
    """
    import io
    import tokenize

    found: list[tuple[int, str]] = []
    with path.open("rb") as handle:
        source = handle.read().decode("utf-8")
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type in (tokenize.COMMENT, tokenize.STRING):
            continue
        if token.string.strip():
            found.append((token.start[0], token.string))
    return found


def test_no_source_module_names_a_brand_colour() -> None:
    """The property that makes a customer's palette possible.

    `COMMERCIAL_READINESS.md` R2 requires a future customer to bring their own
    colours without inheriting Polymation's. That is only true if the code asks
    for roles, so this checks the whole source tree rather than trusting that
    the refactor was complete.

    Comments and docstrings are exempt — several explain why these names went
    away — so this tokenises rather than grepping lines.
    """
    offenders: list[str] = []
    for path in sorted((REPOSITORY_ROOT / "src").rglob("*.py")):
        for line_number, text in _code_tokens(path):
            if text in RETIRED_NAMES:
                offenders.append(f"{path.relative_to(REPOSITORY_ROOT)}:{line_number}: {text}")
    assert offenders == [], "\n".join(offenders)


def test_no_source_module_hardcodes_an_approved_hex_value() -> None:
    """The approved values belong in configuration, not in code."""
    wanted = {value.upper() for value in APPROVED_PALETTE.values()}
    offenders: list[str] = []
    for path in sorted((REPOSITORY_ROOT / "src").rglob("*.py")):
        for line_number, text in _code_tokens(path):
            if text.upper() in wanted:
                offenders.append(f"{path.relative_to(REPOSITORY_ROOT)}:{line_number}")
    assert offenders == [], "\n".join(offenders)


def test_accents_are_offered_in_the_brands_own_order(channel: ChannelConfig) -> None:
    """So the channel stays recognisable instead of each template inventing one."""
    declared = [channel.brand.role(role) for role in ACCENT_ROLES]
    offered = list(accent_cycle(channel.brand, Surface.PRIMARY))
    assert offered, "the primary surface must offer at least one accent"
    assert offered == [spec for spec in dict.fromkeys(declared) if spec in offered]


def test_every_surface_is_backed_by_a_role(channel: ChannelConfig) -> None:
    for surface, role in SURFACE_ROLES.items():
        assert scheme_for(surface, channel.brand).background == channel.brand.role(role)


def test_the_primary_surface_is_comfortable(channel: ChannelConfig) -> None:
    scheme = scheme_for(Surface.PRIMARY, channel.brand)
    assert scheme.comfortable
    assert scheme.contrast["primary_text"].ratio > 15.0, "white on midnight is very high"


def test_a_surface_with_no_usable_accent_falls_back_rather_than_offering_one(
    channel: ChannelConfig,
) -> None:
    """The alt surface genuinely has none: no accent reaches 4.5:1 on purple.

    Reporting an unusable accent would be worse than reporting none, because a
    template would use it.
    """
    scheme = scheme_for(Surface.ALT, channel.brand)
    for accent_role in ACCENT_ROLES:
        spec = channel.brand.role(accent_role)
        if check_contrast(spec, scheme.background, channel.brand).comfortable:
            pytest.skip("an accent became usable on the alt surface; revisit this test")
    assert scheme.accents == ()
    assert scheme.accent == scheme.primary_text


# --- typography ---------------------------------------------------------------


def test_titles_are_substantially_larger_than_before(channel: ChannelConfig) -> None:
    """The owner called the previous direction restrained. It measurably was."""
    title = TYPE_SCALE[TypeRole.TITLE]
    assert title.size_fraction >= 0.10, "a title must read as a statement"
    assert title.weight.value == "bold"
    # And the hierarchy is steeper than the supporting roles.
    assert title.size_fraction > TYPE_SCALE[TypeRole.SUBTITLE].size_fraction * 2


def test_every_role_still_clears_the_size_floor_at_preview() -> None:
    """Bigger type must not have pushed anything else under the floor."""
    from polymation.branding.legibility import MIN_SIZE_FRACTION

    for role, spec in TYPE_SCALE.items():
        assert spec.size_fraction >= MIN_SIZE_FRACTION, role


def test_the_existing_font_families_were_reused(channel: ChannelConfig) -> None:
    """§7: no new families without demonstrating a creative requirement."""
    families = {font.family for font in channel.brand.typography.proposed_fonts}
    assert families == {"Space Grotesk", "IBM Plex Serif", "Silkscreen"}


def test_japanese_typography_is_preserved(channel: ChannelConfig) -> None:
    from polymation.branding.typography import japanese_is_resolved

    assert japanese_is_resolved(channel.brand)
    for font in channel.brand.typography.proposed_fonts:
        assert font.japanese_family is not None


# --- scrims and veils ---------------------------------------------------------


def test_a_scrim_is_opaque_at_its_named_edge_and_clear_at_the_other(
    channel: ChannelConfig, tmp_path: Path
) -> None:
    rendered = render_color_panel(
        width=200,
        height=200,
        fill_color=channel.brand.role("surface_primary"),
        opacity=1.0,
        destination=tmp_path / "scrim.png",
        brand=channel.brand,
        gradient=GradientDirection.FROM_BOTTOM,
    )
    with Image.open(rendered.path) as image:
        alpha = image.getchannel("A")
        assert alpha.getpixel((100, 198)) > 240, "the bottom edge must be opaque"
        assert alpha.getpixel((100, 1)) < 8, "the top edge must be clear"


def test_the_scrim_ramp_is_eased_not_linear(channel: ChannelConfig, tmp_path: Path) -> None:
    """A linear ramp hazes the subject; the ease concentrates protection low."""
    assert GRADIENT_EASE > 1.0
    rendered = render_color_panel(
        width=100,
        height=400,
        fill_color=channel.brand.role("surface_primary"),
        opacity=1.0,
        destination=tmp_path / "ease.png",
        brand=channel.brand,
        gradient=GradientDirection.FROM_BOTTOM,
    )
    with Image.open(rendered.path) as image:
        middle = image.getchannel("A").getpixel((50, 200))
    assert middle is not None
    assert middle < 0.25 * 255, f"mid-frame alpha {middle} would haze the subject"


@pytest.mark.parametrize("direction", list(GradientDirection))
def test_every_gradient_direction_fades(
    direction: GradientDirection, channel: ChannelConfig, tmp_path: Path
) -> None:
    rendered = render_color_panel(
        width=160,
        height=160,
        fill_color=channel.brand.role("surface_primary"),
        opacity=1.0,
        destination=tmp_path / f"{direction.value}.png",
        brand=channel.brand,
        gradient=direction,
    )
    with Image.open(rendered.path) as image:
        alpha = image.getchannel("A")
        values = [alpha.getpixel((x, y)) for y in (2, 80, 157) for x in (2, 80, 157)]
    assert max(values) > 240 and min(values) < 8, direction


def test_a_gradient_on_a_non_panel_overlay_is_refused() -> None:
    from polymation.schemas.timeline import Overlay

    with pytest.raises(ValueError, match="cannot carry a gradient"):
        Overlay(
            overlay_id="t",
            kind=OverlayKind.TITLE,
            span=SPAN,
            text="x",
            gradient=GradientDirection.FROM_BOTTOM,
        )


def test_a_veil_guarantees_contrast_over_any_imagery(channel: ChannelConfig) -> None:
    """The first contrast claim in this project that holds over unknown media.

    Computed against the brightest image possible, so every darker image beats
    it. Previously, text over imagery could not be checked at all.
    """
    guarantee = guaranteed_contrast_over_veil(
        channel.brand.role("text_primary"),
        channel.brand.role("surface_primary"),
        T.VEIL_OPACITY,
        channel.brand,
    )
    assert guarantee.ratio >= TARGET_CONTRAST_RATIO
    assert guarantee.comfortable


def test_a_thinner_veil_guarantees_less(channel: ChannelConfig) -> None:
    """The failing direction: the guarantee must track the opacity."""
    weak = guaranteed_contrast_over_veil(
        channel.brand.role("text_primary"),
        channel.brand.role("surface_primary"),
        0.2,
        channel.brand,
    )
    assert not weak.comfortable


# --- imagery-first templates --------------------------------------------------


IMAGERY_TEMPLATES = ("title_card", "quote_card", "chapter_marker", "end_card")


def test_the_opening_puts_imagery_behind_everything(channel: ChannelConfig) -> None:
    result = T.title_card(channel.brand, title="A title", span=SPAN, image_asset_id="subject")
    assert result.overlays[0].kind is OverlayKind.IMAGE
    assert result.overlays[0].width_fraction == 1.0
    assert result.overlays[0].height_fraction == 1.0
    assert result.overlays[1].overlay_id.endswith("-scrim")


def test_imagery_templates_protect_their_text(channel: ChannelConfig) -> None:
    builders = {
        "title_card": lambda: T.title_card(
            channel.brand, title="A title", span=SPAN, image_asset_id="s"
        ),
        "quote_card": lambda: T.quote_card(
            channel.brand, quote="A quote.", span=SPAN, image_asset_id="s"
        ),
        "chapter_marker": lambda: T.chapter_marker(
            channel.brand, title="A chapter", span=SPAN, image_asset_id="s"
        ),
        "end_card": lambda: T.end_card(
            channel.brand, headline="The end", span=SPAN, image_asset_id="s"
        ),
    }
    for name, build in builders.items():
        result = build()
        protection = [
            overlay
            for overlay in result.overlays
            if overlay.overlay_id.endswith(("-scrim", "-veil"))
        ]
        assert protection, f"{name} puts text over imagery with no protection"
        panel = protection[0]
        assert panel.width_fraction == 1.0, f"{name}'s protection is not full-bleed"
        assert panel.height_fraction == 1.0, f"{name}'s protection is not full-bleed"


def test_centred_text_templates_veil_rather_than_gradient(
    channel: ChannelConfig,
) -> None:
    """A bottom-up gradient protects the bottom; centred text is not there.

    This is exactly how the quote, chapter and closing cards rendered on their
    first pass over imagery — white type floating over bright regions.
    """
    for build in (
        lambda: T.quote_card(channel.brand, quote="A quote.", span=SPAN, image_asset_id="s"),
        lambda: T.chapter_marker(channel.brand, title="A chapter", span=SPAN, image_asset_id="s"),
        lambda: T.end_card(channel.brand, headline="The end", span=SPAN, image_asset_id="s"),
    ):
        result = build()
        veil = next(o for o in result.overlays if o.overlay_id.endswith("-veil"))
        assert veil.gradient is None, "centred text needs a flat veil"
        assert any("veil-guarantee" in key for key in result.contrast)


def test_the_opening_gradients_because_its_text_is_anchored_low(
    channel: ChannelConfig,
) -> None:
    result = T.title_card(channel.brand, title="A title", span=SPAN, image_asset_id="s")
    scrim = next(o for o in result.overlays if o.overlay_id.endswith("-scrim"))
    assert scrim.gradient is GradientDirection.FROM_BOTTOM


def test_a_comparison_can_carry_two_large_subjects(channel: ChannelConfig) -> None:
    result = T.comparison(
        channel.brand,
        left_label="Left",
        right_label="Right",
        span=SPAN,
        left_image_asset_id="a",
        right_image_asset_id="b",
    )
    images = [o for o in result.overlays if o.kind is OverlayKind.IMAGE]
    assert len(images) == 2
    for overlay in images:
        assert (overlay.width_fraction or 0) > 0.4, "both subjects must be large"
        assert (overlay.height_fraction or 0) > 0.5


def test_a_timeline_event_can_carry_a_thumbnail(channel: ChannelConfig) -> None:
    result = T.historical_timeline(
        channel.brand,
        events=[
            T.TimelineEvent(1995, "Chrono Trigger", image_asset_id="a"),
            T.TimelineEvent(2001, "Okami"),
        ],
        span=SPAN,
    )
    images = [o for o in result.overlays if o.kind is OverlayKind.IMAGE]
    assert len(images) == 1, "only the event with imagery gets a thumbnail"


def test_templates_still_work_with_no_imagery_at_all(channel: ChannelConfig) -> None:
    """Imagery is supported, not required: §6 T02 wants clean presentation too."""
    result = T.title_card(channel.brand, title="A title", span=SPAN)
    assert not any(o.kind is OverlayKind.IMAGE for o in result.overlays)
    assert not any(o.overlay_id.endswith(("-scrim", "-veil")) for o in result.overlays)
    assert [f for f in result.findings if f.severity.value == "error"] == []


def test_an_imagery_card_renders_to_the_right_size(channel: ChannelConfig, tmp_path: Path) -> None:
    """Decoded-pixel evidence that the imagery path composites."""
    subject = tmp_path / "subject.png"
    Image.new("RGB", (1600, 900), (255, 255, 255)).save(subject)
    result = T.title_card(channel.brand, title="A title", span=SPAN, image_asset_id="subject")
    destination = render_card(
        channel.brand,
        ShowcaseCard(result, image_paths={"subject": subject}),
        tmp_path / "card.png",
    )
    with Image.open(destination) as image:
        assert image.size == (1920, 1080)
        colours = image.convert("RGB").getcolors(maxcolors=1 << 20)
    assert colours is not None and len(colours) > 2


# --- specimen readiness -------------------------------------------------------


def _empty() -> tuple[AssetCollection, RightsLedger]:
    now = utc_now()
    return (
        AssetCollection(project_id="p", created_at=now, updated_at=now),
        RightsLedger(project_id="p", created_at=now, updated_at=now),
    )


def test_with_nothing_supplied_the_specimen_is_blocked() -> None:
    assets, rights = _empty()
    readiness = check_readiness(assets, rights)
    assert not readiness.ready
    assert readiness.missing
    assert "BLOCKED" in readiness.summary()


def test_the_blocking_inputs_are_the_non_optional_ones() -> None:
    assets, rights = _empty()
    readiness = check_readiness(assets, rights)
    blocking = {status.requirement.kind for status in readiness.missing}
    assert blocking == {
        InputKind.SUBJECT_IMAGERY,
        InputKind.GAMEPLAY_OR_ANIME_MEDIA,
        InputKind.ANNOTATION_SUBJECT,
    }


def test_every_required_input_explains_what_would_satisfy_it() -> None:
    """A blocked report is only useful if it says what to supply."""
    for requirement in SPECIMEN_INPUTS:
        assert requirement.guidance, requirement.kind
        assert requirement.beat
        assert requirement.categories and requirement.types


def test_material_with_unresolved_rights_does_not_satisfy_anything(
    project: object,
) -> None:
    """Rights are a human judgement and a basis is never a permission.

    An asset whose rights nobody has reviewed is exactly the material that must
    not appear in a creative specimen.
    """
    from polymation.schemas.assets import MediaAsset

    now = utc_now()
    asset = MediaAsset(
        asset_id="asset-0001",
        asset_type=AssetType.IMAGE,
        category=AssetCategory.IMAGES,
        path="assets/images/a.png",
        detected_format="PNG",
        mime_type="image/png",
        size_bytes=10,
        sha256="0" * 64,
        width=1920,
        height=1080,
        original_source="test",
        acquired_at=now,
        rights_record_id="rights-0001",
    )
    assets = AssetCollection(project_id="p", assets=[asset], created_at=now, updated_at=now)
    unreviewed = RightsLedger(
        project_id="p",
        records=[
            RightsRecord(
                rights_record_id="rights-0001",
                asset_id="asset-0001",
                basis=RightsBasis.USER_SUPPLIED,
                review_status=ReviewStatus.UNREVIEWED,
                intended_editorial_use="specimen",
                source="test",
                recorded_at=now,
            )
        ],
        created_at=now,
        updated_at=now,
    )
    readiness = check_readiness(assets, unreviewed)
    assert not readiness.ready
    assert readiness.rights_blocked, "the asset should be reported as rights-blocked"
    for status in readiness.statuses:
        assert "asset-0001" not in status.satisfied_by
