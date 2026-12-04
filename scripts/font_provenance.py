#!/usr/bin/env python3
"""Regenerate the vendored-font provenance record.

Run after adding, replacing or removing a vendored font:

    uv run python scripts/font_provenance.py

Versions are read from each font's own ``name`` table rather than typed in, so
the record cannot drift from the files. That matters: the version first written
by hand for IBM Plex Serif was wrong by three major versions, and the font said
so all along.

Upstream URLs cannot be recovered from a font file, so they are declared below.
Where a family was vendored without its source archive being recorded, that is
stated as such rather than guessed — the committed SHA-256 is then the only
identity claim being made, which is honest and still verifiable.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from polymation.branding.typography import LICENSE_FILENAME, VENDORED_FACES, VENDORED_FONT_ROOT
from polymation.rendering.glyphs import font_coverage, font_names, font_version

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]

#: What cannot be read out of a font file: where it came from.
#:
#: ``archive`` records the exact release asset a family was fetched from, with
#: its own checksum, so the vendoring is reproducible. ``None`` means the
#: archive was not recorded at the time; the per-file checksums below still
#: identify exactly what is committed.
UPSTREAM: dict[str, dict[str, Any]] = {
    "Space Grotesk": {
        "project_url": "https://github.com/floriankarsten/space-grotesk",
        "archive": None,
        "vendored_in": "M0.3",
    },
    "IBM Plex Serif": {
        "project_url": "https://github.com/IBM/plex",
        "archive": None,
        "vendored_in": "M0.3",
    },
    "Silkscreen": {
        "project_url": "https://github.com/jbrus/silkscreen",
        "archive": None,
        "vendored_in": "M0.3",
    },
    "Noto Sans JP": {
        "project_url": "https://github.com/notofonts/noto-cjk",
        "archive": {
            "url": (
                "https://github.com/notofonts/noto-cjk/releases/download/"
                "Sans2.004/16_NotoSansJP.zip"
            ),
            "release_tag": "Sans2.004",
            "filename": "16_NotoSansJP.zip",
            "bytes": 27_139_567,
            "sha256": "2bbdd2c20f30670b39ca735c96d75f1fdabdb348103e43b820cf17701fd22b18",
            "retrieved": "2026-12-04",
        },
        "vendored_in": "M0.3.1",
    },
    "Noto Serif JP": {
        "project_url": "https://github.com/notofonts/noto-cjk",
        "archive": {
            "url": (
                "https://github.com/notofonts/noto-cjk/releases/download/"
                "Serif2.003/12_NotoSerifJP.zip"
            ),
            "release_tag": "Serif2.003",
            "filename": "12_NotoSerifJP.zip",
            "bytes": 36_830_191,
            "sha256": "53bdd2a6e4eb63bf24f7890e018dddb94366e3555d0814c72b74fbb128f328f0",
            "retrieved": "2026-12-04",
        },
        "vendored_in": "M0.3.1",
    },
}

NOTE = (
    "Provenance for every vendored font. Each family is redistributable under SIL "
    "OFL 1.1 and ships its own licence text beside the files; see docs/DECISIONS.md "
    "D-020 and D-023. Versions are read from each font's name table, not declared. "
    "File checksums are of the committed bytes, so replacing a face without "
    "updating this record fails a test."
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def build() -> dict[str, Any]:
    """Assemble the record from the committed files plus :data:`UPSTREAM`."""
    families: list[dict[str, Any]] = []

    for family, faces in VENDORED_FACES.items():
        directory = (VENDORED_FONT_ROOT / next(iter(faces.values()))).parent
        upstream = UPSTREAM.get(family, {})
        licence = directory / LICENSE_FILENAME

        files: list[dict[str, Any]] = []
        for path in sorted(set(VENDORED_FONT_ROOT / relative for relative in faces.values())):
            names = font_names(path)
            files.append(
                {
                    "filename": path.name,
                    "path": str(path.relative_to(REPOSITORY_ROOT)),
                    "bytes": path.stat().st_size,
                    "sha256": _sha256(path),
                    "declared_family": names.get(1),
                    "declared_subfamily": names.get(2),
                    "version": font_version(path),
                    "codepoints": len(font_coverage(path)),
                }
            )

        families.append(
            {
                "family": family,
                "weights": sorted(faces),
                "project_url": upstream.get("project_url"),
                "source_archive": upstream.get("archive"),
                "vendored_in": upstream.get("vendored_in"),
                "licence": "SIL OFL 1.1",
                "licence_file": str(licence.relative_to(REPOSITORY_ROOT)),
                "licence_sha256": _sha256(licence),
                "files": files,
            }
        )

    total = sum(entry["bytes"] for family in families for entry in family["files"])
    return {
        "schema_version": "1.0",
        "note": NOTE,
        "total_bytes": total,
        "total_mib": round(total / (1 << 20), 2),
        "families": families,
    }


def main() -> int:
    """Write the record beside the fonts it describes."""
    record = build()
    destination = VENDORED_FONT_ROOT / "PROVENANCE.json"
    destination.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n")

    print(f"wrote {destination.relative_to(REPOSITORY_ROOT)}")
    for family in record["families"]:
        versions = sorted({str(entry["version"]).split(";")[0] for entry in family["files"]})
        archive = "archive recorded" if family["source_archive"] else "archive NOT recorded"
        print(
            f"  {family['family']:16s} {len(family['files'])} file(s)  "
            f"{', '.join(versions):24s} {archive}"
        )
    print(f"  total {record['total_mib']} MiB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
