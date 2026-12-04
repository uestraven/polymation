"""Specimen sheets for human review: typography, palette, layout stress.

Three things a card gallery cannot show.

A **typography specimen** puts every role at its real size beside its resolved
font file, in Latin and Japanese, so the type scale can be judged as a system
rather than inferred from eight cards that each use three roles.

A **palette sheet** shows every colour with its measured contrast and the role
it is permitted to play, including the pairs the brand cannot use. A palette's
limits are as important to review as its colours, and two of this one's are
constraints the owner needs to see.

**Layout stress** renders the inputs that actually break layouts — long titles,
Japanese titles, mixed scripts, crowded timelines, missing optional fields — so
the failure modes are visible rather than described. Every layout defect in this
project was found this way and none by a unit test on a short string.

Drawn with Pillow through the same text renderer the video path uses, so a face
or a size that is wrong here is wrong in a render too.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw

from polymation.branding import templates as T
from polymation.branding.legibility import check_contrast
from polymation.branding.surfaces import (
    Surface,
    is_decorative_only,
    scheme_for,
)
from polymation.branding.typography import (
    TYPE_SCALE,
    TypeRole,
    family_for_role,
    japanese_family_for_role,
    resolve_role,
    resolve_role_japanese,
)
from polymation.config.channel import ChannelBrand
from polymation.rendering.colors import resolve_rgb
from polymation.rendering.profiles import FINAL_PROFILE
from polymation.rendering.text import render_text_image
from polymation.schemas.timeline import TextStyle
from polymation.schemas.timing import FrameSpan

#: Specimen sheets are drawn at the final profile's width so type appears at the
#: size it will actually render at.
SHEET_WIDTH = FINAL_PROFILE.width

#: Sample strings per role, chosen to be representative of the channel rather
#: than to flatter the face.
LATIN_SAMPLES: dict[TypeRole, str] = {
    TypeRole.WORDMARK: "POLYMATION",
    TypeRole.TITLE: "Why Chrono Trigger Still Feels Like an Adventure",
    TypeRole.SUBTITLE: "Structure, pacing and the shape of a journey",
    TypeRole.LOWER_THIRD: "Chrono Trigger (1995)",
    TypeRole.LOWER_THIRD_SUB: "Square / Super Famicom",
    TypeRole.QUOTE: "We wanted the world to feel continuous.",
    TypeRole.ATTRIBUTION: "Takashi Tokita",
    TypeRole.BODY: "The overworld is one contiguous map, not a set of rooms.",
    TypeRole.LABEL: "Story & World Deep Dive",
    TypeRole.CAPTION: "A proportional timeline: the gaps carry meaning.",
    TypeRole.FOOTNOTE: "Original synthetic fixture",
}

JAPANESE_SAMPLES: dict[TypeRole, str] = {
    TypeRole.WORDMARK: "ポリメーション",
    TypeRole.TITLE: "クロノ・トリガー",
    TypeRole.SUBTITLE: "天空のエスカフローネ",
    TypeRole.LOWER_THIRD: "クロノ・トリガー（1995年）",
    TypeRole.LOWER_THIRD_SUB: "スクウェア / スーパーファミコン",
    TypeRole.QUOTE: "世界が途切れずに続いていると感じてほしかった。",
    TypeRole.ATTRIBUTION: "時田貴司",
    TypeRole.BODY: "1995年にスーパーファミコンで発売された日本のゲームです。",
    TypeRole.LABEL: "日本のアニメーション",
    TypeRole.CAPTION: "1995年 — Super Famicom",
    TypeRole.FOOTNOTE: "鳥山明",
}


@dataclass(frozen=True)
class Specimen:
    """A written specimen sheet."""

    name: str
    path: Path
    width: int
    height: int


def _draw_label(
    image: Image.Image,
    brand: ChannelBrand,
    text: str,
    *,
    x: int,
    y: int,
    size: int,
    colour: str,
    work_dir: Path,
    align_right_at: int | None = None,
) -> int:
    """Draw a small label through the real text renderer. Returns its height."""
    style = TextStyle(
        font_family=family_for_role(brand, "primary"),
        japanese_font_family=japanese_family_for_role(brand, "primary"),
        font_size_px=max(8, min(400, size)),
        color=colour,
        padding_px=0,
        line_spacing_px=max(2, size // 4),
        max_width_fraction=1.0,
    )
    destination = work_dir / f"label-{abs(hash((text, x, y, size))) & 0xFFFFFF:06x}.png"
    rendered = render_text_image(
        text,
        style,
        frame_width=SHEET_WIDTH,
        frame_height=4000,
        destination=destination,
        brand=brand,
    )
    with Image.open(rendered.path) as opened:
        rgba = opened.convert("RGBA")
        left = x if align_right_at is None else align_right_at - rgba.width
        image.paste(rgba, (left, y), rgba)
    return rendered.height


def typography_specimen(brand: ChannelBrand, destination: Path) -> Specimen:
    """Every type role at its real size, in Latin and Japanese, with its face.

    Sizes are the scale's own: a role shown at an arbitrary size tells you
    nothing about whether the scale works.
    """
    work_dir = destination.parent / f".{destination.stem}-work"
    work_dir.mkdir(parents=True, exist_ok=True)

    scheme = scheme_for(Surface.DARK, brand)
    margin = 72
    gutter = 40
    column = (SHEET_WIDTH - 2 * margin - gutter) // 2

    rows: list[tuple[TypeRole, int]] = []
    height = margin
    height += 120  # header
    for role in TypeRole:
        spec = TYPE_SCALE[role]
        size = spec.size_px(FINAL_PROFILE.height)
        # Two sample lines plus the metadata line, generously spaced.
        rows.append((role, height))
        height += int(size * 2.9) + 54
    height += margin

    image = Image.new("RGB", (SHEET_WIDTH, height), resolve_rgb(scheme.background, brand))
    _draw_label(
        image,
        brand,
        "Typography specimen — every role at its rendered size",
        x=margin,
        y=margin,
        size=46,
        colour=scheme.primary_text,
        work_dir=work_dir,
    )
    _draw_label(
        image,
        brand,
        "Left: Latin. Right: Japanese. Sizes are fractions of a 1080-line frame.",
        x=margin,
        y=margin + 58,
        size=26,
        colour=scheme.secondary_text,
        work_dir=work_dir,
    )

    draw = ImageDraw.Draw(image)
    for role, top in rows:
        spec = TYPE_SCALE[role]
        size = spec.size_px(FINAL_PROFILE.height)
        _, latin_face = resolve_role(brand, role)
        japanese_face = resolve_role_japanese(brand, role)

        draw.line(
            [(margin, top - 18), (SHEET_WIDTH - margin, top - 18)],
            fill=resolve_rgb(scheme.accent, brand),
            width=1,
        )

        meta = (
            f"{role.value}   {spec.size_fraction:.4f} of frame height = {size}px   "
            f"{spec.weight.value}   {latin_face.path.name if latin_face.path else 'none'}"
            f"   /   {japanese_face.path.name if japanese_face and japanese_face.path else 'none'}"
        )
        _draw_label(
            image,
            brand,
            meta,
            x=margin,
            y=top,
            size=20,
            colour=scheme.secondary_text,
            work_dir=work_dir,
        )

        sample_top = top + 34
        for index, samples in enumerate((LATIN_SAMPLES, JAPANESE_SAMPLES)):
            style = TextStyle(
                font_family=family_for_role(brand, spec.family_role),
                japanese_font_family=japanese_family_for_role(brand, spec.family_role),
                font_size_px=max(8, min(400, size)),
                color=scheme.primary_text,
                padding_px=0,
                line_spacing_px=spec.line_spacing_px(FINAL_PROFILE.height),
                max_width_fraction=column / SHEET_WIDTH,
            )
            text = samples[role]
            if spec.uppercase:
                text = text.upper()
            rendered = render_text_image(
                text,
                style,
                frame_width=SHEET_WIDTH,
                frame_height=4000,
                destination=work_dir / f"{role.value}-{index}.png",
                brand=brand,
                max_lines=2,
            )
            with Image.open(rendered.path) as opened:
                rgba = opened.convert("RGBA")
                x = margin + index * (column + gutter)
                image.paste(rgba, (x, sample_top), rgba)

    destination.parent.mkdir(parents=True, exist_ok=True)
    image.save(destination, format="PNG")
    return Specimen("typography", destination, image.width, image.height)


def palette_specimen(brand: ChannelBrand, destination: Path) -> Specimen:
    """Palette swatches, measured contrast, permitted roles, and the limits.

    Includes the pairs the brand *cannot* use. Those are owner decisions in
    waiting, and a sheet that only showed what works would hide them.
    """
    work_dir = destination.parent / f".{destination.stem}-work"
    work_dir.mkdir(parents=True, exist_ok=True)

    scheme = scheme_for(Surface.DARK, brand)
    margin = 72
    names = sorted(type(brand.palette).model_fields)
    swatch = 240
    pair_rows = len(names) * (len(names) - 1)
    height = (
        margin
        + 118  # header block
        + swatch
        + 108  # swatch captions, three lines
        + 44  # "Every pair" heading
        + pair_rows * 34
        + 42
        + 46  # surfaces heading
        + len(Surface) * 46
        + margin
    )

    image = Image.new("RGB", (SHEET_WIDTH, height), resolve_rgb(scheme.background, brand))
    draw = ImageDraw.Draw(image)

    _draw_label(
        image,
        brand,
        "Palette, measured — provisional and not yet approved",
        x=margin,
        y=margin,
        size=46,
        colour=scheme.primary_text,
        work_dir=work_dir,
    )
    _draw_label(
        image,
        brand,
        "Contrast floor 3.0:1 (error below), target 4.5:1 (warning below). "
        "WCAG 2.1 formula, thresholds adapted for video.",
        x=margin,
        y=margin + 58,
        size=24,
        colour=scheme.secondary_text,
        work_dir=work_dir,
    )

    # Swatches.
    top = margin + 118
    width = (SHEET_WIDTH - 2 * margin) // len(names)
    for index, name in enumerate(names):
        spec = f"palette:{name}"
        x = margin + index * width
        # Outlined, because a swatch whose colour matches the sheet is
        # otherwise invisible — which is exactly what happened to deep_indigo
        # on the indigo sheet. The same defect class as a panel that cannot be
        # told from its background, in the tool built to review panels.
        draw.rectangle(
            [(x, top), (x + width - 16, top + swatch)],
            fill=resolve_rgb(spec, brand),
            outline=resolve_rgb(scheme.secondary_text, brand),
            width=2,
        )
        role = "decorative only" if is_decorative_only(spec) else "text-bearing surface"
        _draw_label(
            image,
            brand,
            f"{name}\n{getattr(brand.palette, name)}\n{role}",
            x=x,
            y=top + swatch + 12,
            size=22,
            colour=scheme.primary_text,
            work_dir=work_dir,
        )

    # Every pair, measured.
    top = top + swatch + 108
    _draw_label(
        image,
        brand,
        "Every pair",
        x=margin,
        y=top,
        size=30,
        colour=scheme.primary_text,
        work_dir=work_dir,
    )
    top += 44
    for foreground in names:
        for background in names:
            if foreground == background:
                continue
            check = check_contrast(f"palette:{foreground}", f"palette:{background}", brand)
            if check.comfortable:
                verdict, colour = "ok", scheme.secondary_text
            elif check.legible:
                verdict, colour = "below target", scheme.secondary_text
            else:
                verdict, colour = "ILLEGIBLE", scheme.accent
            _draw_label(
                image,
                brand,
                f"{foreground} on {background}    {check.ratio:5.2f}:1    {verdict}",
                x=margin,
                y=top,
                size=22,
                colour=colour,
                work_dir=work_dir,
            )
            top += 34

    # Surfaces.
    top += 42
    _draw_label(
        image,
        brand,
        "Surfaces — text colours assigned by role, then measured",
        x=margin,
        y=top,
        size=30,
        colour=scheme.primary_text,
        work_dir=work_dir,
    )
    top += 46
    for surface in Surface:
        surface_scheme = scheme_for(surface, brand)
        primary = surface_scheme.contrast["primary_text"].ratio
        secondary = surface_scheme.contrast["secondary_text"].ratio
        _draw_label(
            image,
            brand,
            f"{surface.value:6s}  background {surface_scheme.background:26s}  "
            f"primary {primary:5.2f}:1  secondary {secondary:5.2f}:1  "
            f"accent {surface_scheme.accent}",
            x=margin,
            y=top,
            size=22,
            colour=scheme.secondary_text,
            work_dir=work_dir,
        )
        top += 46

    destination.parent.mkdir(parents=True, exist_ok=True)
    image.save(destination, format="PNG")
    return Specimen("palette", destination, image.width, image.height)


#: The inputs that actually break layouts.
STRESS_CASES: tuple[tuple[str, str], ...] = (
    ("long-english", "Why Chrono Trigger Still Feels Like an Adventure Thirty Years Later"),
    ("long-japanese", "クロノ・トリガーが三十年経っても冒険のように感じられる理由について"),
    ("mixed-script", "クロノ・トリガー and the Shape of a 1995 Adventure"),
    ("short", "Okami"),
)


def layout_stress_specimen(brand: ChannelBrand, destination: Path) -> Specimen:
    """Render the title card against each stress case, tiled for comparison.

    The point is the *relationship* between elements under stress: a title that
    wraps to three lines must push its subtitle down, and that is only visible
    when the cases sit side by side.
    """
    from polymation.branding.showcase import ShowcaseCard, render_card

    work_dir = destination.parent / f".{destination.stem}-work"
    work_dir.mkdir(parents=True, exist_ok=True)
    span = FrameSpan(start_frame=0, duration_frames=300)

    cells: list[tuple[str, Path]] = []
    for name, title in STRESS_CASES:
        card = ShowcaseCard(
            T.title_card(
                brand,
                title=title,
                subtitle="Structure, pacing and the shape of a journey",
                pillar="Story & World Deep Dive",
                release_info="1995 · Super Famicom",
                span=span,
            )
        )
        cells.append((name, render_card(brand, card, work_dir / f"{name}.png")))

    # Plus the crowded timeline, whose failure is an error rather than a wrap.
    crowded = T.historical_timeline(
        brand,
        heading="Nine events on one axis",
        events=[
            T.TimelineEvent(1990 + index, f"A Fairly Long Title {index}") for index in range(9)
        ],
        span=span,
    )
    cells.append(
        ("crowded-timeline", render_card(brand, ShowcaseCard(crowded), work_dir / "crowded.png"))
    )

    # And a card with every optional field absent.
    bare = T.title_card(brand, title="Okami", span=span)
    cells.append(("minimal", render_card(brand, ShowcaseCard(bare), work_dir / "minimal.png")))

    columns = 2
    cell_width, cell_height = SHEET_WIDTH // columns, (SHEET_WIDTH // columns) * 9 // 16
    rows = (len(cells) + columns - 1) // columns
    label_height = 40

    scheme = scheme_for(Surface.DARK, brand)
    image = Image.new(
        "RGB",
        (columns * cell_width, rows * (cell_height + label_height)),
        resolve_rgb(scheme.background, brand),
    )
    for index, (name, path) in enumerate(cells):
        x = (index % columns) * cell_width
        y = (index // columns) * (cell_height + label_height)
        with Image.open(path) as opened:
            image.paste(opened.convert("RGB").resize((cell_width, cell_height)), (x, y))
        _draw_label(
            image,
            brand,
            name,
            x=x + 12,
            y=y + cell_height + 8,
            size=24,
            colour=scheme.secondary_text,
            work_dir=work_dir,
        )

    destination.parent.mkdir(parents=True, exist_ok=True)
    image.save(destination, format="PNG")
    return Specimen("layout-stress", destination, image.width, image.height)


def write_all(brand: ChannelBrand, output_dir: Path) -> list[Specimen]:
    """Write all three specimen sheets."""
    output_dir.mkdir(parents=True, exist_ok=True)
    return [
        typography_specimen(brand, output_dir / "typography-specimen.png"),
        palette_specimen(brand, output_dir / "palette-and-components.png"),
        layout_stress_specimen(brand, output_dir / "layout-stress-tests.png"),
    ]
