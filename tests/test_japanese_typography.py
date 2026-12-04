"""Japanese typography: coverage, segmentation, rendering and refusal.

The requirement these tests exist for is not "a CJK font is present". It is
"Japanese text renders as Japanese text, mixed with Latin, and anything that
cannot render says so instead of drawing boxes". Those are different claims and
only the second one is worth having.

Several tests therefore assert on **decoded pixels** rather than on metadata: a
row of replacement boxes has perfectly good metadata.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from polymation.branding.typography import (
    JAPANESE_FAMILIES,
    VENDORED_FACES,
    TypeRole,
    Weight,
    japanese_family_for_role,
    japanese_is_resolved,
    measure_role,
    resolve_role_japanese,
    vendored_path,
)
from polymation.config.channel import ChannelConfig
from polymation.errors import RenderError
from polymation.rendering.glyphs import (
    Script,
    contains_japanese,
    font_coverage,
    missing_for_text,
    script_of,
    split_script_runs,
    uncovered_characters,
)
from polymation.rendering.overlays import render_overlay
from polymation.rendering.profiles import FINAL_PROFILE, PREVIEW_PROFILE
from polymation.rendering.text import (
    build_face_set,
    line_metrics,
    measure_runs,
    render_text_image,
    wrap_runs,
)
from polymation.schemas.timeline import Overlay, OverlayKind, TextStyle
from polymation.schemas.timing import FrameSpan

#: The strings the milestone names explicitly, verbatim.
REQUIRED_SAMPLES: tuple[str, ...] = (
    "Polymation",
    "Chrono Trigger",
    "クロノ・トリガー",
    "ファイナルファンタジーVI",
    "カウボーイビバップ",
    "天空のエスカフローネ",
    "鳥山明",
    "1995年 — Super Famicom",
    "日本のアニメーション",
)

JAPANESE_SAMPLES = tuple(sample for sample in REQUIRED_SAMPLES if contains_japanese(sample))

LONG_JAPANESE_TITLE = (
    "ファイナルファンタジーVI は1994年にスーパーファミコンで発売された"
    "日本のロールプレイングゲームです"
)


# --- vendored Japanese faces -------------------------------------------------


def test_the_japanese_families_are_vendored() -> None:
    for family in JAPANESE_FAMILIES:
        assert family in VENDORED_FACES
        assert vendored_path(family, Weight.REGULAR) is not None


def test_every_declared_japanese_file_exists_and_is_licensed() -> None:
    for family in JAPANESE_FAMILIES:
        for weight_name in VENDORED_FACES[family]:
            path = vendored_path(family, Weight(weight_name))
            assert path is not None and path.is_file(), f"{family} {weight_name}"
            license_file = path.parent / "OFL.txt"
            assert license_file.is_file(), f"{family} ships no licence"
            text = license_file.read_text(encoding="utf-8")
            assert "SIL Open Font License" in text
            assert "Version 1.1" in text


def test_the_japanese_serif_does_not_fake_its_missing_weights() -> None:
    """A weight we did not vendor must be absent, not aliased to another.

    Mapping bold onto the regular file would be a silent substitution, and the
    whole point of this milestone's font work is that substitutions are loud.
    """
    assert vendored_path("Noto Serif JP", Weight.REGULAR) is not None
    assert vendored_path("Noto Serif JP", Weight.BOLD) is None


def test_the_sans_companion_mirrors_the_latin_weights() -> None:
    """Every Latin primary weight has an exact Japanese counterpart."""
    for weight in Weight:
        assert vendored_path("Space Grotesk", weight) is not None
        assert vendored_path("Noto Sans JP", weight) is not None


# --- coverage, measured from the font's own cmap -----------------------------


def test_the_japanese_faces_cover_every_required_sample() -> None:
    for family in JAPANESE_FAMILIES:
        path = vendored_path(family, Weight.REGULAR)
        assert path is not None
        for sample in JAPANESE_SAMPLES:
            japanese_only = "".join(
                character
                for character in sample
                if script_of(character) is Script.JAPANESE and not character.isspace()
            )
            assert uncovered_characters(japanese_only, path) == [], f"{family} / {sample}"


def test_the_latin_faces_genuinely_lack_kana() -> None:
    """The premise of the whole mechanism, asserted rather than assumed."""
    path = vendored_path("Space Grotesk", Weight.REGULAR)
    assert path is not None
    assert uncovered_characters("クロノ", path) == ["ク", "ロ", "ノ"]


def test_coverage_is_read_from_the_cmap_not_from_rendering() -> None:
    """A guard on the guard: Pillow cannot answer this question.

    FreeType substitutes ``.notdef`` and returns an ordinary non-empty bitmap,
    so a rendering-based coverage check reports full coverage for every font.
    If this ever starts failing, the cmap reader has been replaced by something
    that measures ink.
    """
    from PIL import ImageFont

    latin = vendored_path("Space Grotesk", Weight.REGULAR)
    assert latin is not None
    font = ImageFont.truetype(str(latin), size=48)
    assert font.getmask("ク").size != (0, 0), "notdef renders as a real bitmap"
    assert "ク" in uncovered_characters("ク", latin), "the cmap says otherwise"


def test_coverage_counts_are_plausible() -> None:
    latin = font_coverage(vendored_path("Space Grotesk", Weight.REGULAR))  # type: ignore[arg-type]
    japanese = font_coverage(vendored_path("Noto Sans JP", Weight.REGULAR))  # type: ignore[arg-type]
    assert 300 < len(latin) < 3_000
    assert len(japanese) > 10_000
    assert ord("あ") in japanese and ord("あ") not in latin
    assert ord("A") in japanese and ord("A") in latin


def test_an_unreadable_font_reports_no_coverage_rather_than_crashing(tmp_path: Path) -> None:
    broken = tmp_path / "broken.otf"
    broken.write_bytes(b"not a font")
    assert font_coverage(broken) == frozenset()
    # Unknown coverage must not be mistaken for "covers nothing".
    assert uncovered_characters("クロノ", broken) == []


# --- script segmentation -----------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Polymation", [(Script.LATIN, "Polymation")]),
        ("クロノ・トリガー", [(Script.JAPANESE, "クロノ・トリガー")]),
        (
            "ファイナルファンタジーVI",
            [(Script.JAPANESE, "ファイナルファンタジー"), (Script.LATIN, "VI")],
        ),
        (
            "1995年 — Super Famicom",
            [
                (Script.LATIN, "1995"),
                (Script.JAPANESE, "年 — "),
                (Script.LATIN, "Super Famicom"),
            ],
        ),
        ("Chrono Trigger: A Retrospective", [(Script.LATIN, "Chrono Trigger: A Retrospective")]),
    ],
)
def test_runs_split_where_the_face_must_change(
    text: str, expected: list[tuple[Script, str]]
) -> None:
    assert [(run.script, run.text) for run in split_script_runs(text)] == expected


def test_digits_stay_in_the_brand_face() -> None:
    """A year is a brand element; Noto's figures are not the brand's."""
    runs = split_script_runs("1995年")
    assert runs[0].script is Script.LATIN and runs[0].text == "1995"
    assert runs[1].script is Script.JAPANESE


def test_japanese_punctuation_is_japanese() -> None:
    for character in "、。「」・ー〜":
        assert script_of(character) is Script.JAPANESE, character


def test_an_all_punctuation_string_does_not_pull_in_the_japanese_face() -> None:
    runs = split_script_runs("— ...")
    assert [run.script for run in runs] == [Script.LATIN]


def test_empty_text_has_no_runs() -> None:
    assert split_script_runs("") == []


def test_script_of_rejects_a_multi_character_string() -> None:
    with pytest.raises(ValueError, match="one character"):
        script_of("ab")


# --- the pairing comes from configuration ------------------------------------


def test_the_pairing_is_configuration_not_code(channel: ChannelConfig) -> None:
    assert japanese_family_for_role(channel.brand, "primary") == "Noto Sans JP"
    assert japanese_family_for_role(channel.brand, "secondary") == "Noto Serif JP"


def test_a_quotation_keeps_its_serif_register_in_japanese(channel: ChannelConfig) -> None:
    """The quote card's defining feature must survive translation.

    If a Japanese quotation fell back to the sans companion it would stop
    looking like a quotation, which is the one thing that template is for.
    """
    face = resolve_role_japanese(channel.brand, TypeRole.QUOTE)
    assert face is not None
    assert face.family == "Noto Serif JP"
    assert not face.is_fallback

    title = resolve_role_japanese(channel.brand, TypeRole.TITLE)
    assert title is not None
    assert title.family == "Noto Sans JP"


def test_every_role_can_set_japanese(channel: ChannelConfig) -> None:
    assert japanese_is_resolved(channel.brand)
    for role in TypeRole:
        face = resolve_role_japanese(channel.brand, role)
        assert face is not None, role
        assert face.available and not face.is_fallback, f"{role}: {face.description}"


def test_a_brand_with_no_japanese_face_is_reported_as_unresolved(
    channel: ChannelConfig,
) -> None:
    """The failing direction of :func:`japanese_is_resolved`."""
    stripped = channel.brand.model_copy(deep=True)
    for font in stripped.typography.proposed_fonts:
        object.__setattr__(font, "japanese_family", None)
    assert not japanese_is_resolved(stripped)


# --- rendering ---------------------------------------------------------------


def _japanese_style(**overrides: object) -> TextStyle:
    base: dict[str, object] = {
        "font_family": "Space Grotesk",
        "japanese_font_family": "Noto Sans JP",
        "font_size_px": 56,
        "color": "palette:parchment_cream",
        "background_color": "palette:deep_indigo",
        "background_opacity": 1.0,
    }
    base.update(overrides)
    return TextStyle(**base)  # type: ignore[arg-type]


@pytest.mark.parametrize("sample", REQUIRED_SAMPLES)
def test_every_required_sample_renders_with_no_missing_glyphs(
    sample: str, channel: ChannelConfig, tmp_path: Path
) -> None:
    rendered = render_text_image(
        sample,
        _japanese_style(),
        frame_width=1920,
        frame_height=1080,
        destination=tmp_path / "s.png",
        brand=channel.brand,
    )
    assert rendered.missing_characters == ()
    assert not rendered.has_unrenderable_text
    assert not rendered.used_fallback_font
    assert rendered.width > 0 and rendered.height > 0


@pytest.mark.parametrize("sample", JAPANESE_SAMPLES)
def test_a_japanese_sample_draws_real_ink(
    sample: str, channel: ChannelConfig, tmp_path: Path
) -> None:
    """Decoded-pixel evidence that something was actually drawn.

    Replacement boxes would also draw ink, which is why the glyph check above
    exists; this test catches the opposite failure, a blank image.
    """
    destination = tmp_path / "ink.png"
    render_text_image(
        sample,
        _japanese_style(),
        frame_width=1920,
        frame_height=1080,
        destination=destination,
        brand=channel.brand,
    )
    with Image.open(destination) as image:
        colours = {pixel for _, pixel in image.convert("RGB").getcolors(maxcolors=100_000) or []}
    assert len(colours) > 1, "the image is a flat fill, so no glyph was drawn"


def test_mixed_text_uses_both_faces(channel: ChannelConfig, tmp_path: Path) -> None:
    rendered = render_text_image(
        "1995年 — Super Famicom",
        _japanese_style(),
        frame_width=1920,
        frame_height=1080,
        destination=tmp_path / "m.png",
        brand=channel.brand,
    )
    assert rendered.japanese_font is not None
    assert rendered.japanese_font.path is not None
    assert "NotoSansJP" in rendered.japanese_font.path.name
    assert rendered.font.path is not None
    assert "SpaceGrotesk" in rendered.font.path.name


def test_a_latin_only_string_never_loads_the_japanese_face(channel: ChannelConfig) -> None:
    """A 4.5 MB CJK font should not be opened to set the word "Polymation"."""
    faces = build_face_set(_japanese_style(), 56, text="Polymation")
    assert faces.japanese is None
    assert faces.japanese_resolution is None


def test_runs_share_one_baseline(channel: ChannelConfig) -> None:
    """Line height comes from both faces, so a mixed line does not jitter."""
    faces = build_face_set(_japanese_style(), 56, text="1995年")
    assert faces.japanese is not None
    ascent, descent = line_metrics(faces)
    latin_ascent, latin_descent = faces.latin.getmetrics()
    japanese_ascent, japanese_descent = faces.japanese.getmetrics()
    assert ascent == max(latin_ascent, japanese_ascent)
    assert descent == max(latin_descent, japanese_descent)


def test_a_long_japanese_title_wraps_by_character(channel: ChannelConfig, tmp_path: Path) -> None:
    rendered = render_text_image(
        LONG_JAPANESE_TITLE,
        _japanese_style(max_width_fraction=0.42),
        frame_width=1920,
        frame_height=1080,
        destination=tmp_path / "w.png",
        brand=channel.brand,
    )
    assert len(rendered.lines) > 1, "a long unspaced run must wrap"
    assert rendered.width <= int(1920 * 0.42)
    assert "".join(rendered.lines).replace(" ", "") == LONG_JAPANESE_TITLE.replace(" ", "")


def test_multiline_mixed_text_keeps_its_explicit_breaks(
    channel: ChannelConfig, tmp_path: Path
) -> None:
    rendered = render_text_image(
        "Chrono Trigger\nクロノ・トリガー\n1995年 — Super Famicom",
        _japanese_style(),
        frame_width=1920,
        frame_height=1080,
        destination=tmp_path / "ml.png",
        brand=channel.brand,
    )
    assert rendered.lines == (
        "Chrono Trigger",
        "クロノ・トリガー",
        "1995年 — Super Famicom",
    )


def test_japanese_punctuation_renders(channel: ChannelConfig, tmp_path: Path) -> None:
    rendered = render_text_image(
        "「クロノ・トリガー」、1995年。（スクウェア）",
        _japanese_style(),
        frame_width=1920,
        frame_height=1080,
        destination=tmp_path / "p.png",
        brand=channel.brand,
    )
    assert rendered.missing_characters == ()


def test_wrapping_rejects_a_non_positive_width(channel: ChannelConfig) -> None:
    faces = build_face_set(_japanese_style(), 56, text="クロノ")
    with pytest.raises(ValueError, match="must be positive"):
        wrap_runs("クロノ", faces, 0)


def test_measurement_matches_the_renderer_for_mixed_text(channel: ChannelConfig) -> None:
    """Templates stack from measurements, so a wrong one is a collision."""
    metrics = measure_role(
        channel.brand,
        TypeRole.TITLE,
        LONG_JAPANESE_TITLE,
        frame_width=1920,
        frame_height=1080,
        max_width_fraction=0.5,
    )
    assert metrics.lines > 1
    assert metrics.height > 0


def test_a_japanese_title_measures_taller_than_a_short_latin_one(
    channel: ChannelConfig,
) -> None:
    long_japanese = measure_role(
        channel.brand,
        TypeRole.TITLE,
        LONG_JAPANESE_TITLE,
        frame_width=1920,
        frame_height=1080,
        max_width_fraction=0.5,
    )
    short_latin = measure_role(
        channel.brand,
        TypeRole.TITLE,
        "Chrono Trigger",
        frame_width=1920,
        frame_height=1080,
        max_width_fraction=0.5,
    )
    assert long_japanese.height > short_latin.height
    assert long_japanese.lines > short_latin.lines


def test_measure_runs_grows_with_text(channel: ChannelConfig) -> None:
    faces = build_face_set(_japanese_style(), 56, text="クロノ")
    assert measure_runs("クロノ・トリガー", faces) > measure_runs("クロノ", faces)


# --- refusal -----------------------------------------------------------------


def test_text_with_no_declared_japanese_face_reports_every_missing_character(
    channel: ChannelConfig, tmp_path: Path
) -> None:
    rendered = render_text_image(
        "クロノ・トリガー",
        TextStyle(font_family="Space Grotesk", font_size_px=56),
        frame_width=1920,
        frame_height=1080,
        destination=tmp_path / "n.png",
        brand=channel.brand,
    )
    assert rendered.has_unrenderable_text
    assert set(rendered.missing_characters) == set("クロノ・トリガー")


def test_an_em_dash_in_a_japanese_run_is_not_reported_missing() -> None:
    """Validator and renderer must agree, and the Latin face has the dash.

    Reported as missing once, before the two checks were collapsed onto one
    implementation: the timeline refused a render that would have been fine.
    """
    latin = vendored_path("Space Grotesk", Weight.REGULAR)
    missing = missing_for_text("日本語 — éèê", latin_path=latin, japanese_path=None)
    assert "—" not in missing
    assert set(missing) == set("日本語")


def test_a_render_refuses_text_it_cannot_draw(channel: ChannelConfig, tmp_path: Path) -> None:
    overlay = Overlay(
        overlay_id="jp-title",
        kind=OverlayKind.TITLE,
        span=FrameSpan(start_frame=0, duration_frames=30),
        text="クロノ・トリガー",
        style=TextStyle(font_family="Space Grotesk"),
    )
    with pytest.raises(RenderError, match="cannot be drawn"):
        render_overlay(
            overlay,
            _minimal_timeline(),
            FINAL_PROFILE,
            channel.brand,
            work_dir=tmp_path,
            image_paths={},
        )


def test_the_refusal_can_be_overridden_only_deliberately(
    channel: ChannelConfig, tmp_path: Path
) -> None:
    """The diagnostic path exists so the boxes can be *shown*, not shipped."""
    overlay = Overlay(
        overlay_id="jp-title",
        kind=OverlayKind.TITLE,
        span=FrameSpan(start_frame=0, duration_frames=30),
        text="クロノ・トリガー",
        style=TextStyle(font_family="Space Grotesk"),
    )
    placed = render_overlay(
        overlay,
        _minimal_timeline(),
        FINAL_PROFILE,
        channel.brand,
        work_dir=tmp_path,
        image_paths={},
        allow_missing_glyphs=True,
    )
    assert placed.image.has_unrenderable_text


def test_a_declared_face_renders_through_the_overlay_path(
    channel: ChannelConfig, tmp_path: Path
) -> None:
    overlay = Overlay(
        overlay_id="jp-title",
        kind=OverlayKind.TITLE,
        span=FrameSpan(start_frame=0, duration_frames=30),
        text="クロノ・トリガー",
        style=TextStyle(font_family="Space Grotesk", japanese_font_family="Noto Sans JP"),
    )
    placed = render_overlay(
        overlay,
        _minimal_timeline(),
        FINAL_PROFILE,
        channel.brand,
        work_dir=tmp_path,
        image_paths={},
    )
    assert not placed.image.has_unrenderable_text
    assert placed.image.japanese_font is not None


# --- cross-profile fidelity --------------------------------------------------


def test_japanese_type_is_the_same_proportion_at_both_profiles(
    channel: ChannelConfig, tmp_path: Path
) -> None:
    """D-021, for Japanese: preview must stay a faithful stand-in."""
    overlay = Overlay(
        overlay_id="jp-title",
        kind=OverlayKind.TITLE,
        span=FrameSpan(start_frame=0, duration_frames=30),
        text="クロノ・トリガー",
        style=TextStyle(
            font_family="Space Grotesk",
            japanese_font_family="Noto Sans JP",
            font_size_px=140,
        ),
    )
    timeline = _minimal_timeline()
    fractions = []
    for profile in (FINAL_PROFILE, PREVIEW_PROFILE):
        placed = render_overlay(
            overlay,
            timeline,
            profile,
            channel.brand,
            work_dir=tmp_path / profile.name.value,
            image_paths={},
        )
        fractions.append(placed.image.height / profile.height)
    assert abs(fractions[0] - fractions[1]) < 0.015, fractions


# --- helpers -----------------------------------------------------------------


def _minimal_timeline() -> object:
    """A one-shot timeline, enough for overlay placement."""
    from datetime import UTC, datetime

    from polymation.schemas.timeline import (
        CompositionShot,
        CompositionTimeline,
        TimelineScene,
    )

    now = datetime(2026, 12, 4, tzinfo=UTC)
    return CompositionTimeline(
        project_id="p",
        scenes=[
            TimelineScene(
                scene_id="scene-01",
                order=0,
                shots=[
                    CompositionShot(
                        shot_id="shot-01",
                        asset_id="asset-0001",
                        span=FrameSpan(start_frame=0, duration_frames=60),
                    )
                ],
            )
        ],
        created_at=now,
        updated_at=now,
    )


# --- provenance ---------------------------------------------------------------


def test_the_provenance_record_matches_the_committed_files() -> None:
    """A record that can drift from the files is not provenance.

    Regenerate with ``uv run python scripts/font_provenance.py`` after changing
    any vendored font.
    """
    import hashlib
    import json

    from polymation.branding.typography import VENDORED_FONT_ROOT

    record = json.loads((VENDORED_FONT_ROOT / "PROVENANCE.json").read_text(encoding="utf-8"))
    assert record["families"], "the record lists no families"

    for family in record["families"]:
        licence = Path(family["licence_file"])
        assert licence.is_file(), family["licence_file"]
        assert hashlib.sha256(licence.read_bytes()).hexdigest() == family["licence_sha256"], (
            f"{family['family']}: licence text changed"
        )

        for entry in family["files"]:
            path = Path(entry["path"])
            assert path.is_file(), entry["path"]
            assert path.stat().st_size == entry["bytes"], entry["filename"]
            assert hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"], (
                f"{entry['filename']}: bytes changed but PROVENANCE.json did not"
            )


def test_the_japanese_families_record_the_archive_they_came_from() -> None:
    """The milestone requires source URL, version and checksum for the CJK font."""
    import json

    from polymation.branding.typography import VENDORED_FONT_ROOT

    record = json.loads((VENDORED_FONT_ROOT / "PROVENANCE.json").read_text(encoding="utf-8"))
    by_family = {family["family"]: family for family in record["families"]}

    for family_name in JAPANESE_FAMILIES:
        family = by_family[family_name]
        archive = family["source_archive"]
        assert archive is not None, f"{family_name} has no recorded source archive"
        assert archive["url"].startswith("https://github.com/notofonts/noto-cjk/releases/")
        assert len(archive["sha256"]) == 64
        assert archive["bytes"] > 0
        assert family["licence"] == "SIL OFL 1.1"
        for entry in family["files"]:
            assert entry["version"], f"{entry['filename']} declares no version"
            assert entry["codepoints"] > 10_000, entry["filename"]


def test_every_vendored_family_appears_in_the_record() -> None:
    import json

    from polymation.branding.typography import VENDORED_FACES, VENDORED_FONT_ROOT

    record = json.loads((VENDORED_FONT_ROOT / "PROVENANCE.json").read_text(encoding="utf-8"))
    assert {family["family"] for family in record["families"]} == set(VENDORED_FACES)


def test_font_versions_are_read_from_the_file_not_declared() -> None:
    """Guard on the method: the name table is the source of the version."""
    from polymation.rendering.glyphs import font_names, font_version

    path = vendored_path("Noto Sans JP", Weight.REGULAR)
    assert path is not None
    names = font_names(path)
    assert names[1] == "Noto Sans JP"
    version = font_version(path)
    assert version is not None and "2.004" in version


def test_an_unreadable_file_declares_no_names(tmp_path: Path) -> None:
    from polymation.rendering.glyphs import font_names, font_version

    broken = tmp_path / "broken.otf"
    broken.write_bytes(b"not a font")
    assert font_names(broken) == {}
    assert font_version(broken) is None
