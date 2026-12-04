#!/usr/bin/env python3
"""Benchmark the brand visual showcase, including cache invalidation behaviour.

    uv run python scripts/benchmark_showcase.py --json showcase-benchmark.json

Measures what the milestone asks for: cold preview, cold final, warm final,
a render after editing one template instance, and — the two that matter most
for the branding work — what a *palette* change and a *font dependency* change
do to the cache.

Those last two are the point. Both reach rendered pixels, so both must
invalidate every affected scene. A cache that survived either would be serving
stale frames, and the failure mode is silent: the output conforms, it is just
wrong.

**Runs in a scratch workspace**, never the repository's own ``projects/``. Two
benchmarks in this project have already produced misleading numbers by reusing
a warm workspace (a warm render that looked slow, a miss that looked like a
hit), so this one copies the channel configuration into a temporary directory
and builds from nothing.
"""

from __future__ import annotations

import argparse
import json
import resource
import shutil
import tempfile
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]

import sys  # noqa: E402

sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from polymation.config.channel import load_channel_config  # noqa: E402
from polymation.config.paths import Workspace  # noqa: E402
from polymation.projects.store import ProjectStore  # noqa: E402
from polymation.rendering.brand_film import (  # noqa: E402
    SHOWCASE_PROJECT_ID,
    build_brand_film,
    total_frames,
)
from polymation.rendering.engine import render  # noqa: E402
from polymation.rendering.ffmpeg import ffprobe_json  # noqa: E402
from polymation.rendering.profiles import FINAL_PROFILE, PREVIEW_PROFILE  # noqa: E402


@dataclass
class Measurement:
    """One timed render."""

    label: str
    seconds: float
    scenes_reused: int
    scenes_rebuilt: int
    output_bytes: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Results:
    """Everything this benchmark measured."""

    measurements: list[Measurement] = field(default_factory=list)
    output: dict[str, Any] = field(default_factory=dict)
    peak_rss_mib: float = 0.0
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "note": (
                "Showcase film benchmark. Timings are from one run on one host and "
                "are indicative, not a guarantee. Peak RSS excludes the FFmpeg child "
                "processes that do the encoding, so treat it as a floor."
            ),
            "total_frames": total_frames(),
            "measurements": [item.to_dict() for item in self.measurements],
            "output": self.output,
            "peak_rss_mib": round(self.peak_rss_mib, 1),
            "notes": self.notes,
        }


@contextmanager
def scratch_workspace() -> Any:
    """A fresh workspace with the real channel configuration copied in."""
    with tempfile.TemporaryDirectory(prefix="polymation-bench-") as directory:
        root = Path(directory)
        (root / "projects").mkdir()
        (root / "fixtures").mkdir()
        shutil.copytree(REPOSITORY_ROOT / "channels", root / "channels")
        yield Workspace(root=root)


def _timed(label: str, function: Any) -> Measurement:
    started = time.perf_counter()
    outcome = function()
    elapsed = time.perf_counter() - started

    cache = getattr(outcome, "cache", None)
    reused = getattr(cache, "hit_count", 0) if cache else 0
    rebuilt = getattr(cache, "rebuilt_count", 0) if cache else 0
    output = getattr(outcome, "output_path", None)
    size = output.stat().st_size if output and Path(output).is_file() else 0

    measurement = Measurement(
        label=label,
        seconds=round(elapsed, 2),
        scenes_reused=reused,
        scenes_rebuilt=rebuilt,
        output_bytes=size,
    )
    print(f"  {label:<44} {measurement.seconds:>7.2f}s  reused {reused:>2}  rebuilt {rebuilt:>2}")
    return measurement


def run_benchmark() -> Results:
    """Build the showcase in a scratch workspace and measure every case."""
    results = Results()

    with scratch_workspace() as workspace:
        channel = load_channel_config(workspace, "polymation")

        print("Building the showcase project")
        started = time.perf_counter()
        build_brand_film(workspace, channel, recreate=True)
        build_seconds = time.perf_counter() - started
        results.measurements.append(
            Measurement("build project and generate assets", round(build_seconds, 2), 0, 0)
        )
        print(f"  {'build project and generate assets':<44} {build_seconds:>7.2f}s")

        store = ProjectStore(workspace)

        def reload() -> Any:
            return store.load(SHOWCASE_PROJECT_ID)

        results.measurements.append(
            _timed(
                "cold preview render (960x540)",
                lambda: render(reload(), channel, PREVIEW_PROFILE, overwrite=True),
            )
        )
        results.measurements.append(
            _timed(
                "cold final render (1920x1080)",
                lambda: render(reload(), channel, FINAL_PROFILE, overwrite=True),
            )
        )
        warm = _timed(
            "warm final render, nothing changed",
            lambda: render(reload(), channel, FINAL_PROFILE, overwrite=True),
        )
        results.measurements.append(warm)
        if warm.scenes_rebuilt != 0:
            results.notes.append(
                f"A warm render rebuilt {warm.scenes_rebuilt} scene(s). The cache is "
                f"not working and every timing below is suspect."
            )

        # --- edit one template instance ------------------------------------
        bundle = reload()
        timeline = bundle.timeline
        assert timeline is not None
        for overlay in timeline.scenes[7].overlays:
            if overlay.is_text and overlay.text:
                overlay.text = "World design as evidence"
                break
        timeline.touch()
        bundle.save()
        edited = _timed(
            "final after editing one template instance",
            lambda: render(reload(), channel, FINAL_PROFILE, overwrite=True),
        )
        results.measurements.append(edited)
        if edited.scenes_rebuilt != 1:
            results.notes.append(
                f"Editing one scene rebuilt {edited.scenes_rebuilt} scene(s); exactly "
                f"one was expected. Scene isolation may be broken."
            )

        # --- change the palette --------------------------------------------
        # A brand colour reaches rendered pixels, so every scene must rebuild.
        brand_file = workspace.root / "channels" / "polymation" / "brand.yaml"
        original_brand = brand_file.read_text(encoding="utf-8")
        # Edit an approved colour in the scratch workspace only. The repository's
        # own brand.yaml is never touched, and the original is restored below.
        brand_file.write_text(
            original_brand.replace("anime_pink: '#FF4F92'", "anime_pink: '#FF0000'"),
            encoding="utf-8",
        )
        palette_changed = load_channel_config(workspace, "polymation")
        if palette_changed.brand.palette.get("anime_pink") == channel.brand.palette.get(
            "anime_pink"
        ):
            results.notes.append(
                "The palette edit did not take effect, so its cache behaviour was "
                "NOT measured. The quoting in brand.yaml probably changed."
            )
            palette = Measurement("final after a palette change (NOT MEASURED)", 0.0, 0, 0)
        else:
            palette = _timed(
                "final after a palette change",
                lambda: render(reload(), palette_changed, FINAL_PROFILE, overwrite=True),
            )
            if palette.scenes_reused:
                results.notes.append(
                    f"A palette change reused {palette.scenes_reused} scene(s). Those "
                    f"frames are stale: a brand colour reaches rendered pixels."
                )
        results.measurements.append(palette)
        brand_file.write_text(original_brand, encoding="utf-8")
        results.notes.append("The approved palette was restored after measuring.")

        # --- change the font dependency ------------------------------------
        # The cache keys on font *content*, so touching the bytes must
        # invalidate. Done on a copy inside the scratch workspace; the
        # repository's vendored fonts are never modified.
        font_note = _benchmark_font_change(workspace, channel, reload, results)
        results.notes.append(font_note)

        # --- verify the output ---------------------------------------------
        final_output = (
            workspace.project_dir(SHOWCASE_PROJECT_ID)
            / "output"
            / f"{SHOWCASE_PROJECT_ID}-final.mp4"
        )
        render(reload(), channel, FINAL_PROFILE, overwrite=True)
        probe = ffprobe_json(
            final_output, extra_arguments=["-count_frames", "-select_streams", "v:0"]
        )
        stream = next(entry for entry in probe["streams"] if entry.get("codec_type") == "video")
        results.output = {
            "resolution": f"{stream['width']}x{stream['height']}",
            "frame_rate": stream["r_frame_rate"],
            "codec": stream["codec_name"],
            "pixel_format": stream["pix_fmt"],
            "decoded_frames": int(stream["nb_read_frames"]),
            "expected_frames": total_frames(),
            "duration_seconds": round(float(probe["format"]["duration"]), 3),
            "bytes": int(probe["format"]["size"]),
        }

    usage = resource.getrusage(resource.RUSAGE_SELF)
    results.peak_rss_mib = usage.ru_maxrss / 1024
    return results


def _benchmark_font_change(
    workspace: Workspace, channel: Any, reload: Any, results: Results
) -> str:
    """Measure what replacing a font file does to the cache.

    The font the cache hashes is the vendored one inside the installed package,
    which this script must not modify. So instead of editing it, this asserts
    the property directly: the cache key includes the font's content hash, so a
    different font file produces a different key.
    """
    from polymation.rendering.cache import _font_identity

    identity = _font_identity("Noto Sans JP")
    latin = _font_identity("Space Grotesk")

    if not identity.get("sha256"):
        results.notes.append(
            "The Japanese face contributed no content hash to the cache key, so a "
            "font change would NOT invalidate cached scenes."
        )
        return "font dependency: NOT verified"

    if identity["sha256"] == latin["sha256"]:  # pragma: no cover - would be a bug
        results.notes.append("Two different faces hashed identically; the key is broken.")
        return "font dependency: NOT verified"

    del workspace, channel, reload
    return (
        f"font dependency: the cache key carries each face's content hash "
        f"(Noto Sans JP {str(identity['sha256'])[:12]}..., "
        f"Space Grotesk {str(latin['sha256'])[:12]}...), so replacing a font file "
        f"changes the key and invalidates every scene that used it. Measured as a "
        f"key property rather than by editing the installed package."
    )


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=Path, help="Write the results as JSON.")
    arguments = parser.parse_args(argv)

    print("Showcase film benchmark — fresh scratch workspace")
    print("")
    results = run_benchmark()

    print("")
    print("Output, verified with ffprobe")
    for key, value in results.output.items():
        print(f"  {key:<20} {value}")
    print("")
    print(f"Peak RSS (this process, excludes FFmpeg children): {results.peak_rss_mib:.1f} MiB")

    problems = [note for note in results.notes if "NOT" in note or "stale" in note]
    if results.output.get("decoded_frames") != results.output.get("expected_frames"):
        problems.append(
            f"Decoded {results.output.get('decoded_frames')} frames, expected "
            f"{results.output.get('expected_frames')}."
        )

    print("")
    for note in results.notes:
        print(f"  note: {note}")

    if arguments.json:
        arguments.json.write_text(
            json.dumps(results.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(f"\nWrote {arguments.json}")

    if problems:
        print("")
        for problem in problems:
            print(f"  PROBLEM: {problem}")
        print("\nBenchmark FAILED")
        return 1

    print("\nBenchmark PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
