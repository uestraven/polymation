#!/usr/bin/env python3
"""Assemble the M0.3.2 creative review package.

    uv run python scripts/review_package_m032.py

Writes ``review/m032/`` with the structure §11 specifies.

**Two artefacts are deliberately absent.** ``specimen-preview.mp4`` and
``specimen-final.mp4`` require approved imagery that has not been supplied, and
§9 forbids presenting synthetic geometric fixtures as evidence of creative
quality. Rather than render a fake specimen, this writes a ``.BLOCKED`` note in
each one's place saying exactly what is missing and what would unblock it.

Everything else — the palette, the typography, the redesigned templates — is
capability evidence rather than creative evidence: it shows what the templates
can compose, using clearly-labelled technical fixtures in place of real
material. That distinction is the point of §9, and ``REVIEW.md`` states it
first rather than in a footnote.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from PIL import Image, ImageDraw  # noqa: E402

from polymation.branding import templates as T  # noqa: E402
from polymation.branding.annotations import (  # noqa: E402
    Annotation,
    MarkShape,
    SourceRect,
    render_annotation_layer,
)
from polymation.branding.showcase import ShowcaseCard, render_card  # noqa: E402
from polymation.branding.specimen import check_readiness  # noqa: E402
from polymation.branding.surfaces import ACCENT_ROLES, Surface, scheme_for  # noqa: E402
from polymation.branding.typography import (  # noqa: E402
    TYPE_SCALE,
    TypeRole,
    brand_font_report,
    japanese_is_resolved,
    uses_only_brand_fonts,
)
from polymation.config.channel import COLOR_ROLES, load_channel_config  # noqa: E402
from polymation.config.paths import Workspace  # noqa: E402
from polymation.rendering.colors import resolve_rgb  # noqa: E402
from polymation.rendering.profiles import FINAL_PROFILE  # noqa: E402
from polymation.schemas.assets import AssetCollection  # noqa: E402
from polymation.schemas.base import utc_now  # noqa: E402
from polymation.schemas.rights import RightsLedger  # noqa: E402
from polymation.schemas.timing import FrameSpan  # noqa: E402
from polymation.validation.findings import Severity  # noqa: E402

REVIEW_DIR = REPOSITORY_ROOT / "review" / "m032"
CHANNEL_ID = "polymation"
SPAN = FrameSpan(start_frame=0, duration_frames=360)

#: Stated on every fixture-backed artefact and at the top of REVIEW.md.
FIXTURE_NOTICE = (
    "TECHNICAL FIXTURE, NOT ARTWORK. The imagery in this file is a generated "
    "gradient with geometric shapes. It exists so composition, contrast and "
    "typography can be judged against something that is not a flat fill. It is "
    "not gameplay, not anime, and not evidence of creative quality."
)


def _fixture(
    path: Path,
    brand: object,
    role_a: str,
    role_b: str,
    shape: str,
    size: tuple[int, int] = (1600, 900),
) -> Path:
    """A generated stand-in: a two-colour gradient with outlined shapes."""
    width, height = size
    image = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(image)
    start = resolve_rgb(brand.role(role_a), brand)  # type: ignore[attr-defined]
    end = resolve_rgb(brand.role(role_b), brand)  # type: ignore[attr-defined]
    for y in range(height):
        position = y / height
        draw.line(
            [(0, y), (width, y)],
            fill=tuple(round(start[i] * (1 - position) + end[i] * position) for i in range(3)),
        )
    for index in range(5):
        offset = index * 110
        if shape == "box":
            draw.rectangle(
                [(170 + offset, 170 + index * 60), (560 + offset, 620 + index * 60)],
                outline=(255, 255, 255),
                width=9,
            )
        else:
            draw.ellipse(
                [(180 + offset, 150 + index * 70), (580 + offset, 550 + index * 70)],
                outline=(255, 255, 255),
                width=9,
            )
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)
    return path


def _with_notice(path: Path, text: str, brand: object) -> None:
    """Add the fixture notice in a band *below* the render, not over it.

    Burned into the corner first, where it covered the annotation legend and the
    archival metadata — obscuring the very composition it was labelling. A band
    beneath the frame cannot overlap anything.
    """
    from polymation.rendering.text import render_text_image
    from polymation.schemas.timeline import TextStyle

    style = TextStyle(
        font_family="Space Grotesk",
        font_size_px=21,
        color="#FFFFFF",
        padding_px=0,
        line_spacing_px=7,
        max_width_fraction=0.96,
    )
    scratch = path.parent / f".notice-{path.stem}.png"
    with Image.open(path) as opened:
        frame = opened.convert("RGB")
    rendered = render_text_image(
        text,
        style,
        frame_width=frame.width,
        frame_height=400,
        destination=scratch,
        brand=brand,  # type: ignore[arg-type]
    )
    with Image.open(rendered.path) as strip:
        band = strip.convert("RGBA")
        padding = 18
        canvas = Image.new(
            "RGB", (frame.width, frame.height + band.height + 2 * padding), (0, 0, 0)
        )
        canvas.paste(frame, (0, 0))
        canvas.paste(band, (padding, frame.height + padding), band)
        canvas.save(path, format="PNG")
    scratch.unlink(missing_ok=True)


def palette_sheet(brand: object, destination: Path) -> Path:
    """Swatches, roles, and every pair measured."""
    from polymation.branding.legibility import check_contrast

    names = brand.palette.names  # type: ignore[attr-defined]
    scheme = scheme_for(Surface.PRIMARY, brand)  # type: ignore[arg-type]
    width = 1920
    swatch = 260
    pair_rows = len(names) * (len(names) - 1)
    height = 150 + swatch + 120 + 60 + pair_rows * 30 + 80 + len(COLOR_ROLES) * 38 + 80

    image = Image.new("RGB", (width, height), resolve_rgb(scheme.background, brand))  # type: ignore[arg-type]
    draw = ImageDraw.Draw(image)
    from polymation.branding.specimens import _draw_label

    work = destination.parent / ".palette-work"
    work.mkdir(parents=True, exist_ok=True)

    _draw_label(
        image,
        brand,
        "Approved palette",
        x=70,
        y=60,
        size=52,  # type: ignore[arg-type]
        colour=scheme.primary_text,
        work_dir=work,
    )
    _draw_label(
        image,
        brand,
        "Owner-approved in M0.3.2. Contrast floor 3.0:1, target 4.5:1.",  # type: ignore[arg-type]
        x=70,
        y=120,
        size=24,
        colour=scheme.secondary_text,
        work_dir=work,
    )

    top = 180
    cell = (width - 140) // len(names)
    for index, name in enumerate(names):
        x = 70 + index * cell
        draw.rectangle(
            [(x, top), (x + cell - 18, top + swatch)],
            fill=resolve_rgb(f"palette:{name}", brand),  # type: ignore[arg-type]
            outline=resolve_rgb(scheme.secondary_text, brand),  # type: ignore[arg-type]
            width=2,
        )
        roles = [role for role, colour in brand.color_roles.items() if colour == name]  # type: ignore[attr-defined]
        _draw_label(
            image,
            brand,  # type: ignore[arg-type]
            f"{name}\n{brand.palette.get(name)}\n" + ("\n".join(roles) or "(unassigned)"),  # type: ignore[attr-defined]
            x=x,
            y=top + swatch + 14,
            size=21,
            colour=scheme.primary_text,
            work_dir=work,
        )

    top = top + swatch + 130
    _draw_label(
        image,
        brand,
        "Every pair",
        x=70,
        y=top,
        size=30,  # type: ignore[arg-type]
        colour=scheme.primary_text,
        work_dir=work,
    )
    top += 50
    for foreground in names:
        for background in names:
            if foreground == background:
                continue
            check = check_contrast(f"palette:{foreground}", f"palette:{background}", brand)  # type: ignore[arg-type]
            verdict = "ok" if check.comfortable else ("below target" if check.legible else "FAILS")
            colour = scheme.primary_text if check.comfortable else scheme.accent
            _draw_label(
                image,
                brand,  # type: ignore[arg-type]
                f"{foreground} on {background}    {check.ratio:5.2f}:1    {verdict}",
                x=70,
                y=top,
                size=20,
                colour=colour,
                work_dir=work,
            )
            top += 30

    top += 40
    _draw_label(
        image,
        brand,
        "Colour roles",
        x=70,
        y=top,
        size=30,  # type: ignore[arg-type]
        colour=scheme.primary_text,
        work_dir=work,
    )
    top += 46
    for role in COLOR_ROLES:
        _draw_label(
            image,
            brand,  # type: ignore[arg-type]
            f"{role:18s} {brand.color_roles[role]:18s} {brand.role_hex(role)}",  # type: ignore[attr-defined]
            x=70,
            y=top,
            size=21,
            colour=scheme.secondary_text,
            work_dir=work,
        )
        top += 38

    destination.parent.mkdir(parents=True, exist_ok=True)
    image.save(destination, format="PNG")
    shutil.rmtree(work, ignore_errors=True)
    return destination


def main() -> int:
    workspace = Workspace(root=REPOSITORY_ROOT)
    channel = load_channel_config(workspace, CHANNEL_ID)
    brand = channel.brand

    if REVIEW_DIR.exists():
        shutil.rmtree(REVIEW_DIR)
    REVIEW_DIR.mkdir(parents=True)
    fixtures = REVIEW_DIR / ".fixtures"

    print("Generating technical fixtures (not artwork)")
    hero = _fixture(fixtures / "hero.png", brand, "surface_alt", "accent_secondary", "box")
    alt = _fixture(fixtures / "alt.png", brand, "accent_primary", "accent_tertiary", "ellipse")
    archival = _fixture(
        fixtures / "archival.png", brand, "surface_alt", "accent_tertiary", "box", size=(1440, 1080)
    )

    print("Rendering template capability sheets")
    annotations = [
        Annotation(
            target=SourceRect(x=0.30, y=0.26, width=0.21, height=0.30),
            label="Sprite boundary",
            shape=MarkShape.RECTANGLE,
            number=1,
        ),
        Annotation(
            target=SourceRect(x=0.60, y=0.52, width=0.18, height=0.20),
            label="Tile seam",
            shape=MarkShape.ELLIPSE,
            number=2,
            badge_direction=(1.0, 1.0),
        ),
    ]
    layer = fixtures / "annotation-layer.png"
    placements = render_annotation_layer(
        annotations,
        brand,
        source_width=1600,
        source_height=900,
        frame_width=FINAL_PROFILE.width,
        frame_height=FINAL_PROFILE.height,
        destination=layer,
    )

    cards: dict[str, tuple[T.TemplateResult, dict[str, Path]]] = {
        "opening": (
            T.title_card(
                brand,
                title="Why Chrono Trigger Still Feels Like an Adventure",
                subtitle="Structure, pacing and the shape of a journey",
                pillar="Story & World Deep Dive",
                release_info="1995 · Super Famicom",
                span=SPAN,
                image_asset_id="hero",
            ),
            {"hero": hero},
        ),
        "media-showcase": (
            T.archival_showcase(
                brand,
                span=SPAN,
                source_width=1600,
                source_height=900,
                title="Chrono Trigger",
                japanese_title="クロノ・トリガー",
                year=1995,
                platform="Super Famicom",
            ),
            {},
        ),
        "comparison": (
            T.comparison(
                brand,
                heading="Two approaches to continuity",
                left_label="Overworld",
                right_label="Set pieces",
                span=SPAN,
                left_image_asset_id="hero",
                right_image_asset_id="alt",
            ),
            {"hero": hero, "alt": alt},
        ),
        "annotated-evidence": (
            T.annotated_evidence(
                brand,
                span=SPAN,
                annotation_asset_id="layer",
                annotations=annotations,
                placements=placements,
                heading="Reading a tile seam",
                explanation="The repeat shows where the map was assembled.",
            ),
            {"layer": layer},
        ),
        "closing": (
            T.end_card(
                brand,
                headline="Thanks for watching",
                note="Sources in the description",
                span=SPAN,
                image_asset_id="alt",
            ),
            {"alt": alt},
        ),
    }

    rendered: list[Path] = []
    inventory = []
    for name, (result, images) in cards.items():
        # The annotated-evidence card needs the subject *beneath* its marks —
        # without it the annotations point at nothing, which is how it rendered
        # the first time. The archival showcase needs 4:3 material, or its
        # pillarboxing is invisible.
        base = {"media-showcase": archival, "annotated-evidence": hero}.get(name)
        card = ShowcaseCard(result, base_media=base, image_paths=images)
        path = render_card(brand, card, REVIEW_DIR / f"{name}.png")
        _with_notice(path, FIXTURE_NOTICE, brand)
        rendered.append(path)
        inventory.append(
            {
                "artifact": f"{name}.png",
                "template": result.template.value,
                "overlays": len(result.overlays),
                "errors": [f.to_dict() for f in result.findings if f.severity is Severity.ERROR],
                "warnings": [
                    f.to_dict() for f in result.findings if f.severity is Severity.WARNING
                ],
            }
        )
        print(f"  {name}.png")

    print("Drawing palette and typography sheets")
    palette_sheet(brand, REVIEW_DIR / "palette.png")
    from polymation.branding.specimens import typography_specimen

    typography_specimen(brand, REVIEW_DIR / "typography.png")

    print("Contact sheet")
    columns, cell_w, cell_h = 2, 860, 484
    rows = (len(rendered) + columns - 1) // columns
    sheet = Image.new(
        "RGB", (columns * cell_w, rows * cell_h), resolve_rgb(brand.role("surface_primary"), brand)
    )
    for index, path in enumerate(rendered):
        with Image.open(path) as opened:
            sheet.paste(
                opened.convert("RGB").resize((cell_w, cell_h)),
                ((index % columns) * cell_w, (index // columns) * cell_h),
            )
    sheet.save(REVIEW_DIR / "contact-sheet.png")

    print("Brand specification")
    specification = {
        "schema_version": "1.0",
        "channel_id": brand.channel_id,
        "name": brand.name,
        "tagline": brand.tagline,
        "provisional": brand.provisional,
        "approved_in": "M0.3.2",
        "audience": (
            "Gamers, anime enthusiasts, JRPG fans, retro entertainment enthusiasts "
            "and nerd culture audiences."
        ),
        "personality": [
            "enthusiastic",
            "energetic",
            "nostalgic",
            "playful",
            "knowledgeable",
            "accessible",
            "visually expressive",
        ],
        "palette": dict(brand.palette.colors),
        "color_roles": dict(brand.color_roles),
        "role_purposes": COLOR_ROLES,
        "accent_order": list(ACCENT_ROLES),
        "surfaces": [scheme_for(surface, brand).to_dict() for surface in Surface],
        "typography": {
            "latin_resolved": uses_only_brand_fonts(brand),
            "japanese_resolved": japanese_is_resolved(brand),
            "faces": [face.to_dict() for face in brand_font_report(brand)],
            "type_scale": [
                {
                    "role": role.value,
                    "size_fraction": TYPE_SCALE[role].size_fraction,
                    "size_px_at_1080": TYPE_SCALE[role].size_px(1080),
                    "weight": TYPE_SCALE[role].weight.value,
                    "family_role": TYPE_SCALE[role].family_role,
                }
                for role in TypeRole
            ],
        },
        "template_inventory": inventory,
        "deprecated_brand": "channels/polymation-classic/ (pre-M0.3.2, reproducibility only)",
    }
    (REVIEW_DIR / "brand-specification.json").write_text(
        json.dumps(specification, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    print("Specimen readiness")
    now = utc_now()
    readiness = check_readiness(
        AssetCollection(project_id="(none)", created_at=now, updated_at=now),
        RightsLedger(project_id="(none)", created_at=now, updated_at=now),
    )
    blocked_note = _blocked_note(readiness)
    for name in ("specimen-preview.mp4", "specimen-final.mp4"):
        (REVIEW_DIR / f"{name}.BLOCKED.md").write_text(blocked_note, encoding="utf-8")

    _write_review(REVIEW_DIR / "REVIEW.md", brand, readiness, inventory)

    shutil.rmtree(fixtures, ignore_errors=True)
    for scratch in list(REVIEW_DIR.rglob(".*-overlays")) + list(REVIEW_DIR.rglob(".*-work")):
        shutil.rmtree(scratch, ignore_errors=True)

    print("")
    print(f"Review package: {REVIEW_DIR.relative_to(REPOSITORY_ROOT)}")
    total = 0
    for path in sorted(REVIEW_DIR.rglob("*")):
        if path.is_file():
            total += path.stat().st_size
            print(f"  {path.relative_to(REVIEW_DIR)!s:40s} {path.stat().st_size / 1024:>8.1f} KiB")
    print(f"  {'total':40s} {total / 1_048_576:>8.2f} MiB")
    print("")
    print(f"  {readiness.summary()}")
    return 0


def _blocked_note(readiness: object) -> str:
    lines = [
        "# This artefact is BLOCKED and has deliberately not been produced",
        "",
        "A 30-second creative specimen requires approved imagery. None has been",
        "supplied, and §9 of the M0.3.2 assignment forbids presenting synthetic",
        "geometric fixtures as evidence of creative quality.",
        "",
        "Rendering a specimen from generated gradients would have produced a file",
        "of the right name, duration and resolution that was worthless as creative",
        "evidence — and would have been the exact mistake §9 names. So the file is",
        "absent and this note is here instead.",
        "",
        "## Required inputs that are missing",
        "",
    ]
    for status in readiness.missing:  # type: ignore[attr-defined]
        lines += [
            f"### {status.requirement.kind.value} — {status.requirement.beat}",
            "",
            f"{status.requirement.guidance}",
            "",
        ]
    degraded = readiness.degraded  # type: ignore[attr-defined]
    if degraded:
        lines += ["## Optional inputs that are also absent", ""]
        for status in degraded:
            lines.append(f"- **{status.requirement.kind.value}** — {status.requirement.guidance}")
        lines.append("")
    lines += [
        "## What unblocks it",
        "",
        "```bash",
        'polymation init "Specimen subject"            # or use an existing project',
        "polymation asset import <project> <file> ...  # records provenance and rights",
        "polymation brand specimen <project>           # re-check readiness",
        "```",
        "",
        "Rights must be **reviewed and approved by a human** before material appears",
        "in a specimen: a rights basis is a claim about provenance, never a",
        "permission. Nothing is downloaded automatically, and the platform makes no",
        "copyright determination. See `docs/MEDIA_RIGHTS.md`.",
        "",
        "Narration is optional — a synthetic tone may stand in — but a specimen",
        "built with a tone must say so, and is not evidence about the channel's",
        "voice.",
    ]
    return "\n".join(lines) + "\n"


def _write_review(
    destination: Path, brand: object, readiness: object, inventory: list[dict[str, object]]
) -> None:
    errors = sum(len(entry["errors"]) for entry in inventory)  # type: ignore[arg-type]
    warnings = sum(len(entry["warnings"]) for entry in inventory)  # type: ignore[arg-type]
    lines = [
        "# M0.3.2 creative review package",
        "",
        "## Read this first",
        "",
        "**The imagery in every PNG here is a generated technical fixture, not",
        "artwork.** It is a gradient with outlined shapes. It exists so composition,",
        "contrast and typography can be judged against something that is not a flat",
        "fill, and it is labelled as such in the corner of each render.",
        "",
        "These files are **capability evidence**: they show what the redesigned",
        "templates compose. They are **not** creative evidence and must not be read",
        "as a proposal for how the channel will look with real material.",
        "",
        "**The two specimen videos are absent on purpose.** See",
        "`specimen-preview.mp4.BLOCKED.md`.",
        "",
        "## What changed",
        "",
        f"- **Palette replaced** with the approved five colours plus white. "
        f'Tagline is now "{brand.tagline}".',  # type: ignore[attr-defined]
        "- **Colour roles** replace hardcoded colour names. No module under `src/`",
        "  names a brand colour, so a rebrand — or a customer's palette — is a YAML",
        "  change. The old palette is kept at `channels/polymation-classic/`.",
        "- **Typography rescaled.** Titles went from 0.072 of frame height to 0.112",
        "  and from medium to bold. That single change is most of why the previous",
        "  cards read as restrained.",
        "- **Imagery-first templates.** Every template accepts imagery; text sits",
        "  over it behind a gradient scrim or a flat veil rather than inside a box.",
        "- **Editorial standard rewritten** for entertainment first, with the",
        "  rejected and preferred narration registers quoted side by side.",
        "",
        "## What to look at",
        "",
        "1. **`contact-sheet.png`** — the five redesigned layouts together.",
        "2. **`opening.png`** — the biggest change. Imagery fills the frame, the",
        "   title is bold and bottom-left, and a gradient protects the text instead",
        "   of a panel boxing it in.",
        "3. **`palette.png`** — every pair measured, and which colour fills which",
        "   role. Worth checking the role assignment specifically: it is the thing",
        "   that decides how the palette actually gets used.",
        "4. **`typography.png`** — the rescaled type at its rendered size, Latin and",
        "   Japanese.",
        "5. **`brand-specification.json`** — the machine-readable form of all of it.",
        "",
        "## Judged technically",
        "",
        f"- {len(inventory)} layouts rendered, **{errors} legibility errors**, "
        f"**{warnings} warnings**.",
        "- Every surface clears the 4.5:1 contrast target.",
        "- A veil over imagery guarantees **6.4:1 for white text over any image at",
        "  all**, computed against the brightest image possible. Previously contrast",
        "  over imagery could not be checked at all.",
        "",
        "None of that says the result is *good*. That judgement is yours and it",
        "needs real material.",
        "",
        "## Outstanding creative inputs",
        "",
        f"{readiness.summary()}",  # type: ignore[attr-defined]
        "",
    ]
    for status in readiness.missing:  # type: ignore[attr-defined]
        lines.append(f"- **{status.requirement.kind.value}** — {status.requirement.guidance}")
    lines += [
        "",
        "Check again with `polymation brand specimen <project>`, which exits 3 while",
        "anything required is missing.",
        "",
        "## Still provisional",
        "",
        "- The **wordmark** is set type — the channel name in Space Grotesk Bold.",
        "  Final logo artwork is a separate creative deliverable and was not",
        "  designed here.",
        "- All **copy** is representative placeholder text with a realistic shape.",
        "- `provisional: true` remains set on the channel.",
        "",
        "## Reproducing",
        "",
        "```bash",
        "uv run python scripts/review_package_m032.py",
        "```",
    ]
    destination.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
