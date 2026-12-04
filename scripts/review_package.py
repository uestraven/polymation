#!/usr/bin/env python3
"""Assemble the human review package for M0.3, and zip it.

    uv run python scripts/review_package.py                # assemble + zip
    uv run python scripts/review_package.py --skip-render   # reuse existing renders
    uv run python scripts/review_package.py --no-zip

Writes ``review/m03/`` with the structure the milestone specifies, then
``review/polymation-m03-review.zip``.

What goes in is deliberately narrow: rendered artefacts, specimen sheets, and
the machine-readable reports behind them. No source media beyond the generated
fixtures already inside the renders, no credentials, no environment details, no
absolute paths from this host — the archive is meant to leave the machine, so
anything host-specific is a leak rather than context.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from polymation.branding import specimens, templates  # noqa: E402
from polymation.branding.showcase import (  # noqa: E402
    SAMPLE_CONTENT,
    build_showcase,
    render_showcase,
)
from polymation.branding.surfaces import Surface, scheme_for  # noqa: E402
from polymation.branding.typography import (  # noqa: E402
    TYPE_SCALE,
    TypeRole,
    brand_font_report,
    japanese_is_resolved,
    uses_only_brand_fonts,
)
from polymation.config.channel import load_channel_config  # noqa: E402
from polymation.config.paths import Workspace  # noqa: E402
from polymation.rendering import brand_film  # noqa: E402
from polymation.rendering.ffmpeg import ffprobe_json  # noqa: E402
from polymation.validation.findings import Severity  # noqa: E402

REVIEW_DIR = REPOSITORY_ROOT / "review" / "m03"
ARCHIVE_PATH = REPOSITORY_ROOT / "review" / "polymation-m03-review.zip"
CHANNEL_ID = "polymation"


@dataclass
class Step:
    """One assembled artefact, for the summary."""

    name: str
    path: Path

    @property
    def size(self) -> int:
        return self.path.stat().st_size if self.path.is_file() else 0


def run(command: list[str], *, description: str) -> None:
    """Run a Polymation CLI command, failing loudly."""
    print(f"  -> {description}")
    # S603/S607: the command is an explicit argument list built from literals
    # in this file by `_polymation`, never from input. No shell is involved.
    result = subprocess.run(  # noqa: S603
        command, cwd=REPOSITORY_ROOT, capture_output=True, text=True
    )
    if result.returncode != 0:
        print(result.stdout[-4000:])
        print(result.stderr[-4000:], file=sys.stderr)
        raise SystemExit(f"{description} failed with exit code {result.returncode}")


def _polymation(*arguments: str) -> list[str]:
    return ["uv", "run", "polymation", *arguments]


def render_film(skip: bool) -> tuple[Path, Path]:
    """Build and render the showcase at both profiles. Returns the two outputs."""
    output_dir = REPOSITORY_ROOT / "projects" / brand_film.SHOWCASE_PROJECT_ID / "output"
    preview = output_dir / f"{brand_film.SHOWCASE_PROJECT_ID}-preview.mp4"
    final = output_dir / f"{brand_film.SHOWCASE_PROJECT_ID}-final.mp4"

    if skip and preview.is_file() and final.is_file():
        print("  -> reusing existing renders")
        return preview, final

    run(_polymation("brand", "showcase", "--recreate"), description="build the showcase project")
    run(
        _polymation("render", brand_film.SHOWCASE_PROJECT_ID, "--preview", "--overwrite"),
        description="render preview (960x540)",
    )
    run(
        _polymation("render", brand_film.SHOWCASE_PROJECT_ID, "--final", "--overwrite"),
        description="render final (1920x1080)",
    )
    return preview, final


def probe(path: Path) -> dict[str, object]:
    """ffprobe a rendered file into a small JSON summary.

    Independent verification: the renderer's own report is not evidence about
    the file on disk. Goes through the project's own ffprobe discovery rather
    than a bare ``ffprobe``, so it uses the same binary a render used and does
    not depend on PATH ordering.
    """
    data = ffprobe_json(path, extra_arguments=["-count_frames", "-select_streams", "v:0"])
    stream = next(entry for entry in data["streams"] if entry.get("codec_type") == "video")
    container = data["format"]
    return {
        "filename": path.name,
        "width": stream["width"],
        "height": stream["height"],
        "frame_rate": stream["r_frame_rate"],
        "codec": stream["codec_name"],
        "pixel_format": stream["pix_fmt"],
        "decoded_frames": int(stream["nb_read_frames"]),
        "duration_seconds": round(float(container["duration"]), 3),
        "bytes": int(container["size"]),
    }


def template_inventory(brand: object, cards: list[object]) -> dict[str, object]:
    """The T01-T08 inventory, with each template's findings."""
    entries = []
    for card in cards:
        result = card.result  # type: ignore[attr-defined]
        entries.append(
            {
                "number": templates.TEMPLATE_NUMBERS[result.template],
                "template": result.template.value,
                "overlay_count": len(result.overlays),
                "background_color": result.background_color,
                "pillarbox_color": result.pillarbox_color,
                "implies_chronology": result.implies_chronology,
                "archival_fit": result.archival_fit.to_dict() if result.archival_fit else None,
                "errors": [
                    finding.to_dict()
                    for finding in result.findings
                    if finding.severity is Severity.ERROR
                ],
                "warnings": [
                    finding.to_dict()
                    for finding in result.findings
                    if finding.severity is Severity.WARNING
                ],
            }
        )
    return {
        "schema_version": "1.0",
        "channel_id": CHANNEL_ID,
        "templates": entries,
        "sample_content": SAMPLE_CONTENT,
        "film": {
            "project_id": brand_film.SHOWCASE_PROJECT_ID,
            "total_frames": brand_film.total_frames(),
            "duration_seconds": brand_film.total_seconds(),
            "scenes": [
                {"scene_id": scene_id, "demonstrates": demonstrates, "frames": frames}
                for scene_id, demonstrates, frames in brand_film.SCENES
            ],
        },
    }


def brand_report(brand: object) -> dict[str, object]:
    """Typography resolution, the type scale, and every surface, measured."""
    return {
        "schema_version": "1.0",
        "channel_id": CHANNEL_ID,
        "provisional": brand.provisional,  # type: ignore[attr-defined]
        "latin_typography_resolved": uses_only_brand_fonts(brand),  # type: ignore[arg-type]
        "japanese_typography_resolved": japanese_is_resolved(brand),  # type: ignore[arg-type]
        "faces": [face.to_dict() for face in brand_font_report(brand)],  # type: ignore[arg-type]
        "type_scale": [
            {
                "role": role.value,
                "size_fraction": TYPE_SCALE[role].size_fraction,
                "size_px_at_1080": TYPE_SCALE[role].size_px(1080),
                "size_px_at_540": TYPE_SCALE[role].size_px(540),
                "weight": TYPE_SCALE[role].weight.value,
                "family_role": TYPE_SCALE[role].family_role,
                "uppercase": TYPE_SCALE[role].uppercase,
            }
            for role in TypeRole
        ],
        "surfaces": [
            scheme_for(surface, brand).to_dict()  # type: ignore[arg-type]
            for surface in Surface
        ],
        "palette": {
            name: getattr(brand.palette, name)  # type: ignore[attr-defined]
            for name in sorted(type(brand.palette).model_fields)  # type: ignore[attr-defined]
        },
    }


def write_review_notes(
    destination: Path,
    *,
    probes: list[dict[str, object]],
    inventory: dict[str, object],
    report: dict[str, object],
) -> None:
    """Write REVIEW.md: what to look at, and what is still the owner's call."""
    film = inventory["film"]
    assert isinstance(film, dict)

    lines = [
        "# M0.3 visual review package",
        "",
        f"Generated from commit-local state of the repository. "
        f"Film: {film['duration_seconds']:.1f}s, {film['total_frames']} frames, "
        f"{len(film['scenes'])} scenes.",  # type: ignore[arg-type]
        "",
        "**This is a technical and artistic specimen, not an episode.** The audio is a",
        "synthetic tone, the copy is representative rather than researched, no rights",
        "are resolved, and nothing here is cleared for publication.",
        "",
        "## What to look at, in order",
        "",
        "1. **`showcase-final.mp4`** — watch it once through. 76 seconds. This is the",
        "   only artefact that shows the visual language behaving as a sequence:",
        "   whether cards hold long enough to read, whether the rhythm works, whether",
        "   the Japanese and Latin typography sit together.",
        "2. **`contact-sheet.png`** — all nine templates at a glance, for comparing",
        "   them against each other rather than in isolation.",
        "3. **`templates/T01` to `T08`** — each layout at full 1920x1080, for detail.",
        "4. **`typography-specimen.png`** — every type role at its rendered size, in",
        "   Latin and Japanese, with the font file backing it. Judge the *scale*: are",
        "   the steps between roles clear, is the caption size survivable at phone",
        "   size, does the Japanese sit comfortably beside the Latin.",
        "5. **`palette-and-components.png`** — every colour pair measured, and the",
        "   three surfaces. The limits matter as much as the colours; see below.",
        "6. **`layout-stress-tests.png`** — the same card under long English, long",
        "   Japanese and mixed-script titles, a deliberately crowded timeline, and a",
        "   card with every optional field absent.",
        "",
        "## Decisions that are yours, not the code's",
        "",
        "- **The palette is provisional and unapproved.** Two measured constraints:",
        "  amber on parchment is 1.75:1 (illegible, so nothing uses it), and vermilion",
        "  cannot carry text that reaches the 4.5:1 target against anything, which is",
        "  why it is now restricted to rules, ticks and annotation marks. If you want",
        "  vermilion to carry text, the palette needs a fourth text-bearing colour.",
        "- **The wordmark is set type, not artwork.** It is Space Grotesk Bold,",
        "  letterspaced. A drawn mark is a commission, not a code change.",
        "- **Copy is representative.** Every string in the film is a placeholder with",
        "  a realistic shape, not researched editorial content.",
        "- **CJK beyond Japanese is uncovered.** Korean and Chinese would need their",
        "  own faces; the channel's scope is Japanese media, so they are out.",
        "",
        "## Rendered output, verified independently with ffprobe",
        "",
        "| File | Resolution | Frames | Duration | Codec | Size |",
        "|---|---|---|---|---|---|",
    ]
    for entry in probes:
        lines.append(
            f"| `{entry['filename']}` | {entry['width']}x{entry['height']} | "
            f"{entry['decoded_frames']} | {entry['duration_seconds']}s | "
            f"{entry['codec']}/{entry['pixel_format']} | "
            f"{int(entry['bytes']) / 1_048_576:.1f} MiB |"  # type: ignore[arg-type]
        )

    faces = report["faces"]
    assert isinstance(faces, list)
    lines += [
        "",
        "## Typography",
        "",
        f"- Latin resolved without substitution: **{report['latin_typography_resolved']}**",
        f"- Japanese resolved without substitution: **{report['japanese_typography_resolved']}**",
        f"- {len(faces)} faces, all vendored under SIL OFL 1.1 with licence text committed.",
        "- Provenance, including the upstream archive URL and SHA-256 for the Noto",
        "  families, is in `font-provenance.json`.",
        "",
        "## Files in this package",
        "",
        "| File | What it is |",
        "|---|---|",
        "| `showcase-preview.mp4` | The film at 960x540 |",
        "| `showcase-final.mp4` | The film at 1920x1080 |",
        "| `contact-sheet.png` | All templates tiled |",
        "| `typography-specimen.png` | Type scale, Latin and Japanese |",
        "| `palette-and-components.png` | Colours, pairs, surfaces |",
        "| `layout-stress-tests.png` | Layouts under hostile input |",
        "| `templates/` | One PNG per template, T01-T08 |",
        "| `template-inventory.json` | Per-template overlays and findings |",
        "| `brand-report.json` | Typography, type scale, surfaces, palette |",
        "| `font-provenance.json` | Every vendored font, with checksums |",
        "| `showcase-benchmark.json` | Showcase render timings and cache invalidation |",
        "| `benchmark.json` | Engine benchmark: frame-exactness and A/V sync |",
        "",
        "## Reproducing this package",
        "",
        "```bash",
        "uv run python scripts/review_package.py",
        "```",
        "",
        "Rebuilds the project, re-renders both profiles, regenerates every sheet and",
        "rewrites the archive.",
        "",
    ]
    destination.write_text("\n".join(lines), encoding="utf-8")


def assemble(*, skip_render: bool, make_zip: bool) -> list[Step]:
    """Build every artefact and lay out the review directory."""
    workspace = Workspace(root=REPOSITORY_ROOT)
    channel = load_channel_config(workspace, CHANNEL_ID)
    brand = channel.brand

    if REVIEW_DIR.exists():
        shutil.rmtree(REVIEW_DIR)
    (REVIEW_DIR / "templates").mkdir(parents=True)

    steps: list[Step] = []

    print("Rendering the film")
    preview, final = render_film(skip_render)
    for source, name in ((preview, "showcase-preview.mp4"), (final, "showcase-final.mp4")):
        target = REVIEW_DIR / name
        shutil.copy2(source, target)
        steps.append(Step(name, target))
    probes = [probe(REVIEW_DIR / "showcase-preview.mp4"), probe(REVIEW_DIR / "showcase-final.mp4")]

    print("Rendering the templates")
    fixtures = REVIEW_DIR / ".fixtures"
    cards = build_showcase(brand, fixtures_dir=fixtures)
    written = render_showcase(
        brand, cards, REVIEW_DIR / "templates", contact_sheet=True, numbered=True
    )
    sheet = next(path for path in written if path.name == "contact-sheet.png")
    sheet.replace(REVIEW_DIR / "contact-sheet.png")
    steps.append(Step("contact-sheet.png", REVIEW_DIR / "contact-sheet.png"))
    for path in sorted((REVIEW_DIR / "templates").glob("*.png")):
        steps.append(Step(f"templates/{path.name}", path))

    print("Drawing specimen sheets")
    for specimen in specimens.write_all(brand, REVIEW_DIR):
        steps.append(Step(specimen.path.name, specimen.path))

    print("Writing reports")
    inventory = template_inventory(brand, cards)
    report = brand_report(brand)
    (REVIEW_DIR / "template-inventory.json").write_text(
        json.dumps(inventory, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (REVIEW_DIR / "brand-report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    shutil.copy2(
        REPOSITORY_ROOT / "src" / "polymation" / "branding" / "fonts" / "PROVENANCE.json",
        REVIEW_DIR / "font-provenance.json",
    )
    for name in ("template-inventory.json", "brand-report.json", "font-provenance.json"):
        steps.append(Step(name, REVIEW_DIR / name))

    # The showcase benchmark is the one that measures *this* milestone; the
    # engine benchmark is included too because the cache behaviour it proves is
    # what makes the showcase timings meaningful.
    showcase_benchmark = REPOSITORY_ROOT / "showcase-benchmark.json"
    if showcase_benchmark.is_file():
        shutil.copy2(showcase_benchmark, REVIEW_DIR / "showcase-benchmark.json")
        steps.append(Step("showcase-benchmark.json", REVIEW_DIR / "showcase-benchmark.json"))

    benchmark = REPOSITORY_ROOT / "benchmark.json"
    target = REVIEW_DIR / "benchmark.json"
    if benchmark.is_file():
        shutil.copy2(benchmark, target)
    else:
        target.write_text(
            json.dumps(
                {
                    "note": (
                        "Not generated in this run. Produce it with "
                        "`uv run python scripts/benchmark.py --json benchmark.json` "
                        "and re-run this script."
                    )
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    steps.append(Step("benchmark.json", target))

    write_review_notes(REVIEW_DIR / "REVIEW.md", probes=probes, inventory=inventory, report=report)
    steps.append(Step("REVIEW.md", REVIEW_DIR / "REVIEW.md"))

    # Working fixtures and overlay scratch are by-products, not artefacts.
    if fixtures.exists():
        shutil.rmtree(fixtures)
    for scratch in list(REVIEW_DIR.rglob(".*-work")) + list(REVIEW_DIR.rglob(".*-overlays")):
        if scratch.is_dir():
            shutil.rmtree(scratch)

    if make_zip:
        print("Archiving")
        ARCHIVE_PATH.parent.mkdir(parents=True, exist_ok=True)
        if ARCHIVE_PATH.exists():
            ARCHIVE_PATH.unlink()
        with zipfile.ZipFile(ARCHIVE_PATH, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(REVIEW_DIR.rglob("*")):
                if path.is_file():
                    archive.write(path, path.relative_to(REVIEW_DIR.parent))
        steps.append(Step(ARCHIVE_PATH.name, ARCHIVE_PATH))

    return steps


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skip-render",
        action="store_true",
        help="Reuse existing renders instead of re-rendering both profiles.",
    )
    parser.add_argument("--no-zip", action="store_true", help="Do not write the archive.")
    arguments = parser.parse_args()

    steps = assemble(skip_render=arguments.skip_render, make_zip=not arguments.no_zip)

    print()
    print(f"Review package: {REVIEW_DIR.relative_to(REPOSITORY_ROOT)}")
    for step in steps:
        print(f"  {step.name:34s} {step.size / 1024:>10.1f} KiB")
    total = sum(step.size for step in steps if step.path.is_relative_to(REVIEW_DIR))
    print(f"  {'total (directory)':34s} {total / 1_048_576:>10.1f} MiB")
    if ARCHIVE_PATH.is_file():
        print(f"\nArchive: {ARCHIVE_PATH.relative_to(REPOSITORY_ROOT)}")
        print(f"  {ARCHIVE_PATH.stat().st_size / 1_048_576:.1f} MiB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
