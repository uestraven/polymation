# Development status

**Last updated:** 2026-12-05 (after the M0.3.2 brand redesign)
**Current milestone:** M0.3 — Branding and Visual Templates
**State:** technically complete; **human creative review outstanding**, and the
creative specimen **blocked on approved imagery**
**Next authorized action:** creative review of `review/m032/`, and supplying
imagery so a specimen can be produced. **M0.4 is not authorized.**

M0.1's and M0.2's status is preserved below for continuity; their gaps are
marked where a later milestone closed them.

---

## 1. What is implemented

### M0.3.2 — the approved brand

**The palette and tagline are approved** (D-025). Five colours plus white:
arcade purple `#8155F5`, electric cyan `#28DEF4`, anime pink `#FF4F92`, power
yellow `#FFD447`, midnight black `#14112B`. Tagline: *Games • Anime • Nerd
Culture*. The previous provisional set is preserved at
`channels/polymation-classic/`, flagged `deprecated`, and still loads and
renders so pre-M0.3.2 renders stay reproducible.

**Colours are data.** `ColorPalette` is a named mapping, and templates ask for
one of seven semantic roles — two surfaces, two text roles, three accents —
mapped in `channels/<id>/brand.yaml`. **No module under `src/` names a brand
colour**, which a test enforces by tokenising the source tree. That is what makes
a customer's own palette possible (`COMMERCIAL_READINESS.md` R2).

Text-bearing versus decorative is **derived by measurement** rather than
declared. On the approved palette every colour can carry comfortable text
somewhere; on the superseded one the derivation independently reproduces
D-024's hand-written conclusion that vermilion could not.

**Imagery-first templates** (D-026). Every template accepts imagery. Two
primitives put text on it: a **scrim**, a full-frame panel with an eased alpha
ramp for text anchored low; and a **veil**, a flat dim for centred text. The
veil carries a guarantee the scrim cannot —
`guaranteed_contrast_over_veil` computes against the brightest image possible,
so 0.68 opacity puts white text at **6.4:1 over any imagery whatsoever**.

**Typography rescaled.** Titles went from 0.072 of frame height to 0.112 and
from medium to bold, tracked tight; supporting roles grew less, so the hierarchy
is steeper. The same three Latin families and both Japanese faces are reused —
no new families.

**Editorial standard rewritten** for entertainment first, education through
entertainment, with the rejected and preferred narration registers quoted side
by side and an explicit list of what a conversational voice does *not* license.

**Creative specimen readiness** is computed. `branding/specimen.py` declares
what §10's beats need, checks a project's assets, and reports the gap;
`polymation brand specimen` exits 3 while anything required is missing. Material
whose rights nobody has approved does not satisfy a requirement.

### M0.3 — branding and visual templates

**Typography, Japanese included.** Five families vendored in-package under SIL
OFL 1.1 (19.59 MiB, 11 files, 5 licences): Space Grotesk, IBM Plex Serif,
Silkscreen, **Noto Sans JP** and **Noto Serif JP** (D-020, D-023). Every role
resolves to a real brand face wherever the package is installed, Japanese
included. `fonts/PROVENANCE.json` records each file's checksum and version, read
from the font's own name table, plus the upstream archive URL and checksum for
the Noto families.

**Mixed-script text.** Text is split into script runs and each drawn with its
declared face on a shared baseline, so `1995年 — Super Famicom` sets the figures
and Latin in Space Grotesk and only the counter in Noto. Digits classify as
Latin so a year keeps the brand's figures. The Japanese companion per family
role is configuration, not code.

**Glyph coverage is read from the font, not from rendering.** FreeType draws
`.notdef` as an ordinary bitmap, so a rendering-based check reports full
coverage for every font. `rendering/glyphs.py` parses the `cmap` directly, in
stdlib, with no new dependency. Text no declared face can draw is **refused** at
timeline validation and at render time, with one deliberate override for the
diagnostic path.

**Eight templates plus two components.** Editorial opening, archival media
showcase, comparative analysis, historical timeline, annotated evidence,
editorial quotation, chapter marker, closing composition — plus the reusable
lower third and the caption style. Media-bearing templates emit overlays and a
fit *recommendation* and transform nothing, so there is no second rendering path
(D-022). An even-spaced timeline draws no continuous axis, because equal gaps on
a continuous rule assert a uniform passage of time the data does not support.
Annotations are declared in source-relative coordinates and mapped through the
same geometry the renderer's fit modes use, so one declaration is correct at both
profiles, contained or cropped.

**The type scale.** Eleven roles, each a fraction of frame height with a weight
and a family *role* mapped through `channels/<id>/brand.yaml`. No template
passes a pixel size.

**Semantic colour roles (D-024).** Three text-bearing surfaces — indigo,
parchment, amber — each with primary text, secondary text and accent assigned by
role and verified by measurement. All three clear 4.5:1. Vermilion is
decorative only: rules, ticks, markers, annotation highlights. The four base
palette values are unchanged and still provisional.

**Legibility and safe area, computed.** WCAG 2.1 relative luminance with
video-adapted thresholds; contrast measured against the *blend* under a
translucent panel; text colour chosen per surface. Collision and overflow are
computed from measured text and returned as actionable errors — nothing shrinks
type to make crowded content fit.

**The showcase film.** A 76.000-second (2280-frame) ten-scene specimen built
from the real templates, with burned-in captions in the brand's caption style
mixing Japanese and Latin, rendered at both profiles and validating with zero
errors and zero warnings. `polymation brand showcase`.

**Review package.** `scripts/review_package.py` assembles `review/m03/` — both
renders, a contact sheet, eight numbered template PNGs, three specimen sheets,
four JSON reports, `REVIEW.md` — and zips it to 4.6 MiB.

**CLI.** `brand fonts`, `brand contrast`, `brand templates --output DIR`,
`brand showcase`.

**Engine fixes made in service of this work.** `scale_style` so font size,
padding and line spacing scale with the profile as offsets already did (D-021);
the "vanishingly small" overlay guard taught to recognise deliberate hairline
rules while still catching sub-pixel overlays; the safe-area offset check scaled
before comparison, so a timeline no longer warns at preview and not at final;
and `CacheStatistics.rebuilt_count` promoted from a dict key to a property.

### M0.2 — composition engine

**Timeline.** `CompositionTimeline`, a separate versioned document from the
storyboard: the storyboard records creative intent, the timeline records
executable placement. Integer frames authoritative for video, integer samples
for audio; at 30 fps / 48 kHz the grids align exactly at 1600 samples per frame,
and an unaligned profile is refused rather than rounded per frame. Every
rounding decision made during compilation is reported, not hidden. Optional:
projects without one (every M0.1 project) load unchanged.

**Composition.** Multi-shot scenes that must tile without gaps. Three
non-distorting fit modes (`contain`, `cover`, explicit `crop`) plus two scaling
kernels, with nearest-neighbour for pixel-art material. Video sources with
trimming, frame-rate and resolution normalisation, and muted source audio by
default. Deterministic pan and zoom over stills, constrained so motion cannot
expose an undefined edge. Seven overlay primitives with nine-point safe-area
anchors and offsets that scale between profiles.

**Text.** Rendered to pixels by Pillow and composited as an image; FFmpeg never
receives text. Wrapping, mid-word breaking for unspaced runs, per-line
alignment, padded background boxes, and a line budget that truncates with an
ellipsis and says it did.

**Audio.** Four independent buses. Per-segment placement, trimming, gain, fades
and explicitly-permitted silence padding. Music ducking as deterministic
automation from the narration's known sample spans. Two-pass EBU R128 loudness
with a true-peak limiter. Per-role stem export.

**Captions.** Externally supplied SRT: import, timing validation, sidecar
export, optional burn-in through the same safe text path.

**Transitions.** Cuts, fades from and to black (neither changes duration), and
within-scene crossfades (overlap accounted for in the spans).

**Profiles.** Preview 960×540 and final 1920×1080, both 30 fps H.264/AAC MP4
with square pixels, identical composition timing, separate caches and outputs.

**Caching.** Content-addressed per-scene and per-assembly caches keyed on
content — asset checksums, font file checksums, brand values, encoder settings,
renderer version, FFmpeg build — and explicitly **not** on timestamps. Entries
validated before reuse and written atomically.

**Integrity.** Advisory `O_EXCL` project locks with evidence-based stale-lock
recovery. Write-ahead journalled multi-document writes with roll-forward
recovery on load. A failed render never replaces a valid output.

**CLI.** `timeline compile|validate`, `render --preview|--final` with
`--scene`/`--force`/`--overwrite`, `cache status|clear`, `inspect`,
`reference build`.

**Reference fixture.** An original 5400-frame (180.000 s) engineering benchmark
with nine A/V synchronisation markers, plus `scripts/benchmark.py`.

### M0.1 — foundation (unchanged)

Project scaffolding and stable identifiers; six versioned document types;
content-based media detection and import with checksums and provenance; a
rights model that refuses to self-approve; validation separating errors from
warnings and structural from render readiness; the 15-second demonstration.

## 2. Validation evidence

**Local only, in two tiers reported separately.**

| Tier | Interpreter | FFmpeg | Command |
|---|---|---|---|
| Host | Python 3.11.4 (Linuxbrew) | 9.1 | `scripts/verify.sh` |
| Pinned | Python 3.12.16 (container) | 7.1.5 | `scripts/verify-python312.sh` |

| Check | Result |
|---|---|
| Tests | **909 passed, 0 failed, 0 errors, 0 skipped** — 206.8 s |
| New in M0.3 | **258 tests**: 70 branding, 60 Japanese typography, 59 layouts, 27 film, 42 redesign |
| Real-FFmpeg integration tests | **48 executed**, none skipped |
| Lint | `ruff check .` → All checks passed |
| Format | `ruff format --check .` → 95 files already formatted |
| Diagnostics | `polymation doctor` → exit 0 |
| Lockfile | `uv sync --frozen` verified |

Both tiers report the same 909 passed, 0 skipped (host 206.8 s, pinned 255.3 s). The pinned tier is what
confirms the point of vendoring: inside the container, with no system fonts at
all, every brand face resolves to `/work/src/polymation/branding/fonts/…` and
the "NOT the brand font" warning is gone.

### Reference fixture, final profile

```
frames decoded   5400  (expected 5400)
duration         180.000000 s
resolution       1920x1080 @ 30/1
video            h264 High yuv420p
audio            aac 48000 Hz 2 ch
file size        20 656 186 bytes
conforms         True  (no deviations)
loudness         -16.0 LUFS integrated, -7.1 dBTP true peak, 3.4 LU range
```

### Benchmarks

| Measurement | Value |
|---|---|
| Fixture build (15 original assets) | 23.1 s |
| Cold preview render | 53.6 s |
| Cold final render | 148.9 s |
| **Warm final, unchanged** | **1.2 s** |
| Final after editing one scene | 76.3 s — **1 rebuilt, 5 reused** |
| Peak RSS (this process only) | 402.7 MiB |

### A/V synchronisation

Nine markers at 0.2, 26.2, 42.0, 58.2, 75.0, 92.2, 122.2, 138.0 and 154.2 s.
**9/9 visual detected, 9/9 audio detected, 0 discrepancies.**

### Branding layer

```
$ polymation brand fonts
  Space Grotesk bold/medium/regular -> SpaceGrotesk-*.otf  (vendored)
  IBM Plex Serif regular            -> IBMPlexSerif-Regular.otf (vendored)
  Noto Sans JP  bold/medium/regular -> NotoSansJP-*.otf     (vendored)
  Noto Serif JP regular             -> NotoSerifJP-Regular.otf (vendored)
  Silkscreen bold                   -> Silkscreen-Bold.ttf  (vendored)
  Every role resolves to a real brand face.

$ polymation brand templates
  title_card            6 overlay(s)  0 error(s)  0 warning(s)
  archival_showcase     4 overlay(s)  0 error(s)  0 warning(s)
  comparison            7 overlay(s)  0 error(s)  0 warning(s)
  historical_timeline  18 overlay(s)  0 error(s)  0 warning(s)
  annotated_evidence    3 overlay(s)  0 error(s)  0 warning(s)
  quote_card            3 overlay(s)  0 error(s)  0 warning(s)
  chapter_marker        4 overlay(s)  0 error(s)  0 warning(s)
  end_card              4 overlay(s)  0 error(s)  0 warning(s)
  lower_third           3 overlay(s)  0 error(s)  0 warning(s)
```

**Zero errors and zero warnings**, under the approved palette. The two warnings
the previous palette carried are gone, and not by relaxing a threshold: amber on
parchment was illegible at 1.75:1 and vermilion could not carry comfortable text
against anything, so the templates had to route around both. Every colour in the
approved palette carries comfortable text somewhere.

One constraint remains, reported rather than worked around: **no accent reaches
4.5:1 on arcade purple**, so a card on the alternate surface differentiates
supporting text by size rather than colour.

Per-criterion evidence: [`ACCEPTANCE_CRITERIA_M032.md`](ACCEPTANCE_CRITERIA_M032.md)
(D01–D15: 13 PASS, 1 OUTSTANDING, 1 NOT EXECUTED),
[`ACCEPTANCE_CRITERIA_M03.md`](ACCEPTANCE_CRITERIA_M03.md)
(C01–C34: 32 PASS, 1 PARTIAL, 1 NOT EXECUTED), [`ACCEPTANCE_CRITERIA_M02.md`](ACCEPTANCE_CRITERIA_M02.md)
(34 PASS, 1 PARTIAL) and [`ACCEPTANCE_CRITERIA.md`](ACCEPTANCE_CRITERIA.md) for
M0.1.

## 3. Pending requirements

Nothing required by M0.3 is outstanding. Everything below is **out of scope** and
listed so the boundary is unambiguous.

Automated topic research · LLM integration · script generation · AI narration
and text-to-speech · AI image generation · AI-generated motion video ·
automatic stock media acquisition · real anime episode acquisition · automatic
speech transcription · the owner's final palette and wordmark · thumbnail
templates · animated motion graphics · shorts rendering · publishing · YouTube API · analytics · web interfaces ·
distributed rendering · database infrastructure.

None is stubbed or faked. Where a data contract exists that a later milestone
will use (`FactualClaim`, `AudioRole.NARRATION`, `RightsRecord.ai_generated`,
`ApprovalStage.PUBLICATION`), it was required by M0.1, M0.2 or M0.3 in its own right
and nothing sits behind it.

## 4. Known gaps and defects

**No known defects.** No test fails and no command misbehaves. Everything below
is a real limitation of what was delivered, not deferred polish.

### Closed since M0.2

- **M-12 (brand values and fonts provisional) — PARTLY CLOSED.** The **font**
  half is resolved: the brand families are vendored and every role resolves to a
  real face, so a render may honestly claim brand typography (D-020). The
  **palette and wordmark** half stands: those are owner decisions that have not
  been made, `channels/polymation/` is still flagged `provisional: true`, and the
  tooling still says so. Restated below as M-16 so the remaining half is not
  mistaken for closed.
- **A latent M0.2 typography defect — FIXED, and it was a real bug.** Overlay
  offsets scaled between profiles but font sizes, padding and line spacing did
  not, so the same overlay occupied 13.1% of frame height at final and 44.8% at
  preview. Preview was not the faithful stand-in M0.2's documentation implied.
  Fixed by `scale_style` (D-021), verified at 13.1% in both profiles, pinned by a
  test that renders every card at both and compares frame fractions.

### Closed since M0.1

- **G-2 (pinned-Python validation) — RESOLVED.** The suite now runs under the
  pinned Python 3.12 in a container with the host tree mounted read-only. No
  privileged host modification was needed (D-014). Residual: the host tier still
  runs 3.11.4 and a different FFmpeg build, so encoded bytes differ between
  tiers; the output *specification* is what is asserted, and byte reproducibility
  holds for a fixed FFmpeg build.
- **G-6 (renderer was a proof of concept) — CLOSED by M0.2**, within the
  boundaries below.
- **G-7 (multi-document writes not atomic as a set) — CLOSED** by the
  write-ahead journal, for every write that goes through `ProjectBundle.save()`.
- **G-8 (no concurrency protection) — CLOSED** by advisory project locks, within
  the limits stated in M-6 below.

### Composition boundaries

**M-1 — No cross-scene crossfades.** Scene-to-scene transitions are a cut or a
fade through black. A cross-scene crossfade would make scene *N*'s output depend
on *N−1*'s, so editing one scene would invalidate its neighbour and per-scene
caching would no longer hold. Both the schema and the validator reject it. The
milestone explicitly permits deferring this; see D-018.

**M-2 — No retiming.** Shots render at 1:1 speed: no slow motion, no speed
ramps. `SourceTrim` carries only a start offset, deliberately, because modelling
a separate source duration would imply support that does not exist.

**M-3 — No motion on video sources.** Pan and zoom apply to stills only;
applying motion to a video asset is a validation error.

**M-4 — No vertical shorts rendering.** Out of scope. The `short` format remains
a valid manifest value with nothing that renders it.

**M-5 — No CJK glyph coverage. — CLOSED for Japanese (M0.3.1).** Noto Sans JP
and Noto Serif JP are vendored; every role resolves a Japanese face; mixed
Japanese and Latin renders per-run on a shared baseline; coverage is read from
each font's `cmap`; and text no declared face can draw is refused rather than
drawn as boxes. Rendered evidence is in `review/m03/`.

**Korean and Chinese remain uncovered**, deliberately — the channel's subject is
Japanese media. Adding them is an owner decision and would follow the same
pattern: vendor the face, declare the pairing in `brand.yaml`, and the cache key
invalidates itself.

### Template boundaries

**M-16 — The palette is approved; the wordmark is still provisional. — PARTLY
CLOSED (M0.3.2).** The owner approved the palette and tagline, so the colour
half is settled. `channels/polymation/` stays flagged `provisional: true`
because the **wordmark** is set type in Space Grotesk Bold rather than artwork,
and a drawn mark is a commission rather than a code change.

The approved palette has no unusable colour: every entry carries comfortable
text in some pairing, which the previous one could not manage. One constraint
remains and is a property of the palette rather than a defect — **no accent
reaches 4.5:1 on arcade purple**, so a card on the alternate surface
differentiates supporting text by size rather than colour. Reported, not worked
around.

**M-21 — No creative specimen exists.** A 30-second specimen needs approved
imagery, and none has been supplied. Generated fixtures are not a substitute and
are never presented as one: `review/m032/` carries a `.BLOCKED.md` note where
each specimen video would be. `polymation brand specimen` names the three
missing inputs and exits 3. This is blocked on a creative input, not on
engineering.

**M-17 — Cards are static.** A card holds still for its span. No motion
graphics, typewriter reveals or animated lower thirds are modelled; the overlay
primitives support a fade in and out, and that is all.

**M-18 — No thumbnail template.** The five cards are in-video. A thumbnail has
different constraints (one still frame, read at 320 px wide, competing in a
grid) and is not covered.

**M-19 — Legibility thresholds are an engineering choice.** The contrast floor
(3.0:1), target (4.5:1), size floor (2.2% of frame height) and reading rate (15
characters per second) adapt WCAG 2.1's formula for video — viewed at distance,
compressed, often on a poor screen. The *formula* is the standard's; the
*numbers* are ours, documented as such. No standards-compliance claim is made.

**M-20 — Legibility is checked, not guaranteed.** The checks catch what can be
computed from colour, size and duration. They cannot tell whether text sits over
a busy region of a photograph, because the check runs on the template's declared
background, not on the composited frame. Reviewing the render is still required.

### Operational limits

**M-6 — Locking is advisory and local.** An `O_EXCL` lock file prevents the
realistic accident — two commands in two terminals on one machine. It does
**not** coordinate across NFS or between hosts, and does not claim to. A stale
lock is broken on evidence (holder pid gone on this host, or past a 3-hour age
limit) and the break is reported.

**M-7 — Superseded cache entries are not garbage-collected.** Editing a scene
leaves its previous entry on disk; after the reference fixture's benchmark the
final scene cache held 7 entries for 6 scenes. `cache status` reports total
bytes so this is visible, and `cache clear` removes them. No automatic eviction
or size cap exists.

**M-8 — Caption burn-in forces a full re-encode.** Captions change pixels, so
the stream-copy assembly path cannot be used. The assembly cache (D-019) makes
this free on a warm render, but a cold render with captions is materially slower
than one without.

**M-9 — Peak memory is only partly measured.** `scripts/benchmark.py` reports
this process's maximum RSS, which **excludes the FFmpeg child processes** that
do the encoding. Treat the figure as a floor, not the true peak.

**M-10 — No green CI run. — WAS WRONG, and is corrected.** This gap asserted a
negative without checking the remote. The workflow has four runs: run 1 failed
on a defect in its own assertion step (since fixed), and runs 2, 3 and 4
**succeeded** — run 3 covering all 27 M0.2 steps on 2026-11-25, run 4 covering
all 35 steps including the five brand steps on commit `84f74e5`, 2026-12-04.

I wrote "never executed remotely" because I had no push authorization and
assumed nothing had been pushed; the owner had pushed. The residual gap is
narrower: **the M0.3.1 commits are unpushed, so no run covers them.** See C31.

### Carried forward from M0.1

**M-11 — No command creates an approval record.** The platform stores, verifies
and invalidates `ApprovalRecord`s, but approving an asset still means
hand-editing `rights.json` and `approvals.json`. Left as a gap rather than
filled with a convenient auto-approve path. Still the likeliest first
owner-requested addition.

**M-12 — Brand values and fonts are provisional. — SUPERSEDED by M-16.** The
font half is closed; the palette and wordmark half is not.

**M-13 — No cross-project index.** `polymation list` reads every manifest from
disk. Fine at this scale.

**M-14 — Checksum verification cost is unbounded**, being proportional to total
media size. `--no-verify-checksums` is the escape hatch.

**M-15 — Downgrading is not supported.** An M0.1 project loads under M0.2
unchanged, but a manifest written by M0.2 carries keys M0.1's `extra="forbid"`
would reject (D-015).

## 5. Environment constraints

| Constraint | Status |
|---|---|
| Python 3.12 not installable on this host | **Worked around** — validated under the pin in a container; host tier runs 3.11.4 (D-014) |
| glibc 2.26 vs `manylinux_2_28` wheels | **Worked around** — the container supplies glibc 2.41 |
| FFmpeg | **Resolved in M0.1** — 9.1 via Linuxbrew, user-local |
| uv | **Resolved in M0.1** — 0.13.10 via pipx, user-local |
| Docker | Available, daemon reachable; used for the pinned-Python tier only |
| No Japanese font | **Resolved in M0.3.1** — Noto Sans JP + Noto Serif JP vendored (D-023) |
| No Korean or Chinese coverage | **Out of scope**, documented (M-5) |
| Brand fonts not installed | **Resolved in M0.3** — vendored in-package, no host install needed (D-020) |
| `/usr/bin/time` absent | Benchmarks use `resource.getrusage` instead |
| Remote CI | **Five runs; four green**, latest on the M0.3.1 commit. M0.3.2 steps not yet run remotely |

Development installs performed, all user-local and without sudo, each with the
owner's explicit approval:

```
brew install ffmpeg      -> /home/linuxbrew/.linuxbrew/bin/{ffmpeg,ffprobe} 9.1
pipx install uv          -> ~/.local/bin/uv 0.13.10
uv python install        -> uv-managed CPython 3.12.16
docker pull python:3.12-slim   (verification container base)
```

No privileged system modification was made.

Local development override on this host, because the pinned interpreter cannot
install Pillow here:

```bash
export UV_PYTHON=/home/linuxbrew/.linuxbrew/bin/python3.11
uv sync --frozen --extra dev
```

## 6. Financial usage

**$0.00.** No paid API, no credential, no metered service. M0.3 added **no new
runtime dependency** either: the same 21 free open-source packages as M0.1, all
pinned in `uv.lock`. The three vendored typefaces are free and OFL-licensed, and
being committed they are never downloaded at build or run time.

No runtime network access exists anywhere in `src/` — nothing imports `urllib`,
`requests`, `httpx` or `socket`, except `socket.gethostname()` in the lock file,
which makes no connection. The test suite requires no network.

---

## 7. Next authorized action

**Creative review of `review/m032/`, and supplying imagery.** Two things are
outstanding and only one of them is engineering work.

```bash
uv run python scripts/review_package_m032.py   # regenerate
cat review/m032/REVIEW.md
```

1. **Look at the redesigned templates.** `contact-sheet.png` and `opening.png`
   are the point. Every PNG's imagery is a generated technical fixture and says
   so on its face — these show what the templates *compose*, not how the channel
   will look with real material.
2. **The palette in use, not in the abstract.** `palette.png` shows every pair
   measured and which colour fills which role. The role assignment is the thing
   that decides how the palette actually gets used, and it is a judgement worth
   checking.
3. **Supply imagery so a specimen can exist (M-21).** Three required inputs are
   missing; `polymation brand specimen <project>` names them. Rights must be
   reviewed and approved by a human before material appears in a specimen.
4. **The wordmark.** Still set type. A drawn mark is a commission.
5. **Rights granularity** (`COMMERCIAL_READINESS.md` R5). The schema cannot
   distinguish "may appear in a video we sell" from "may be delivered as a
   downloadable asset". Worth deciding before any delivery milestone.
6. **Approval records (M-11).** Still hand-edited, and M0.4's pilot will need
   them.

**M0.4 must not be started until that review is complete and authorization is
given.** The wordmark remains provisional, no Polymation episode has been
produced, and nothing has been published.
