# M0.3 acceptance criteria — C01 to C34

**Evaluated:** 2026-12-04, after the M0.3.1 corrective assignment.
**Verdict:** 32 PASS, 1 PARTIAL (C31, remote CI), 0 FAIL, 1 NOT EXECUTED (C34, human creative review).

> ## A discrepancy in the numbering, stated plainly
>
> **No formal M0.3 specification was ever supplied to me.** M0.3's scope came
> from `PROJECT_PLAN.md`, and the matrix produced at the end of M0.3 had
> **seventeen** criteria derived from that scope — preserved at
> [`ACCEPTANCE_CRITERIA_M03_DERIVED17.md`](ACCEPTANCE_CRITERIA_M03_DERIVED17.md).
>
> The M0.3.1 assignment asks for "the complete original M0.3 acceptance matrix
> C01–C34" and names nine criteria by number (C07, C08, C09, C12, C14, C15,
> C17, C25, C26, C34). Those numbers do not correspond to the seventeen.
>
> This matrix therefore has **34 criteria arranged so every criterion the
> assignment names by number appears at that number**, with the remaining
> twenty-four covering the rest of the stated scope. It is a reconstruction, not
> a document I was given; where it differs from the reviewer's intent, that is
> why.

**Caveat on CI, applying throughout:** the workflow **has** a successful run —
run 4, commit `84f74e5`, 35/35 steps green, 2026-12-04. That closes a claim
M0.2's and M0.3's documentation got wrong (C31). The M0.3.1 commits are **not
pushed**, so no run covers the work in this matrix.

| Tier | Interpreter | FFmpeg | How |
|---|---|---|---|
| **Host** | Python 3.11.4 (Linuxbrew) | 9.1 | `scripts/verify.sh` |
| **Pinned** | Python 3.12.16 (container) | 7.1.5 | `scripts/verify-python312.sh` |

Benchmark host: Amazon Linux 2, Linux 5.10.273 x86_64, Intel Xeon Platinum
8252C @ 3.80 GHz, 8 vCPU, 30.6 GiB RAM, FFmpeg 9.1, uv 0.13.10.

---

## Foundations

### C01 — Baseline verification before implementation · **PASS**

Executed before any M0.3.1 code was written.

| Check | Result |
|---|---|
| Branch | `main`, clean tree |
| M0.3 commits identified | `51b3ea9`, `84f74e5` |
| Regression baseline | **719 passed, 0 skipped**, reproduced on this host |
| Lint | `ruff check` / `ruff format --check` clean, 81 files |

**Two reported baseline facts were wrong and are corrected here.** The
assignment states "two unpushed M0.3 commits" and "no successful remote CI
execution". Neither held: `origin/main` was already at `84f74e5`, and the
workflow had green runs on 2026-11-25 plus one on `84f74e5` that completed
successfully while this assignment was in progress. The error was mine — see
C31.

### C02 — Vendored fonts are licensed, provenanced and verifiable · **PASS**

Five families, eleven files, **19.59 MiB**, each under SIL OFL 1.1 with its own
`OFL.txt` committed beside it.

`src/polymation/branding/fonts/PROVENANCE.json` records per family the project
URL, licence, licence checksum; and per file the filename, byte count, SHA-256,
declared family and subfamily, version from the font's own `name` table, and
codepoint count. For the two Noto families it also records the upstream release
asset:

```
Noto Sans JP   Sans2.004   16_NotoSansJP.zip   27,139,567 B
               sha256 2bbdd2c20f30670b39ca735c96d75f1fdabdb348103e43b820cf17701fd22b18
Noto Serif JP  Serif2.003  12_NotoSerifJP.zip  36,830,191 B
               sha256 53bdd2a6e4eb63bf24f7890e018dddb94366e3555d0814c72b74fbb128f328f0
```

Regenerate with `uv run python scripts/font_provenance.py`.
`test_the_provenance_record_matches_the_committed_files` re-hashes every file
and licence, so the record cannot drift from the bytes.

**A correction found by doing this:** IBM Plex Serif's version was recorded by
hand as 6.4.0. The font declares **3.006**. Versions are now read from the
`name` table rather than typed — which is also why the three M0.3 families'
*archives* are recorded as not captured at vendoring time rather than guessed.

### C03 — Latin typography resolves with no substitution · **PASS**

```
$ polymation brand fonts
  Space Grotesk bold/medium/regular -> SpaceGrotesk-*.otf        (vendored)
  Noto Sans JP  bold/medium/regular -> NotoSansJP-*.otf          (vendored)
  IBM Plex Serif regular            -> IBMPlexSerif-Regular.otf  (vendored)
  Noto Serif JP regular             -> NotoSerifJP-Regular.otf   (vendored)
  Silkscreen bold                   -> Silkscreen-Bold.ttf       (vendored)
  Every role resolves to a real brand face.
```

Nine faces, all vendored, none a fallback. Exits 3 if a declared face is missing
or a family lacks its licence. The audit is tested in the failing direction.

### C04 — The type scale is frame-relative · **PASS**

Eleven roles, each a fraction of frame height with a weight and a family *role*.
No template passes a pixel size. Tested: proportionality at arbitrary heights,
sensible ordering, and every role clearing the size floor at the preview profile.

### C05 — Family roles come from configuration · **PASS**

`channels/<id>/brand.yaml` maps `primary`/`secondary`/`accent` to families and
each to its Japanese companion. Rebranding is a configuration change; an unknown
role falls back to `primary` rather than crashing.

### C06 — Preview is typographically faithful to final · **PASS**

The latent M0.2 defect (D-021): offsets scaled between profiles but font size,
padding and line spacing did not, so the same overlay was 13.1% of frame height
at final and 44.8% at preview. Fixed by `scale_style`, verified equal in both,
and pinned by tests that render every card at both profiles and compare frame
fractions — including a Japanese-specific one, because Japanese wraps
differently and sits on different metrics.

---

## Japanese typography

### C07 — Japanese glyph coverage · **PASS**

Noto Sans JP (regular, medium, bold) and Noto Serif JP (regular), vendored.
Coverage read from each font's `cmap`: **16,732** codepoints for the sans,
**16,726** for the serif, against 731 for Space Grotesk.

Every string the assignment names renders with zero missing glyphs:

```
Polymation · Chrono Trigger · クロノ・トリガー · ファイナルファンタジーVI
カウボーイビバップ · 天空のエスカフローネ · 鳥山明
1995年 — Super Famicom · 日本のアニメーション
```

`test_every_required_sample_renders_with_no_missing_glyphs` asserts
`missing_characters == ()`; `test_a_japanese_sample_draws_real_ink` decodes the
PNG and asserts more than one colour, because a glyph check cannot tell a blank
image from a drawn one.

**Rendered PNG evidence showing no replacement boxes:**
`review/m03/typography-specimen.png` (every role in Japanese at its rendered
size) and `review/m03/templates/T06-quote-card.png`. Film scene 7 is the same
content moving.

A Japanese **serif** was vendored deliberately, not for completeness: the quote
card's defining feature is that quoted material is set in a serif, and a
Japanese quotation falling back to the sans would stop reading as a quotation.
`test_a_quotation_keeps_its_serif_register_in_japanese` asserts the resolved
face.

### C08 — Mixed Japanese and Latin rendering · **PASS**

Text is split into script runs, each drawn with its declared face, sharing a
baseline computed from both faces so a mixed line does not jitter.

```
'1995年 — Super Famicom'  ->  latin('1995')  japanese('年 — ')  latin('Super Famicom')
'ファイナルファンタジーVI'   ->  japanese('ファイナルファンタジー')  latin('VI')
```

**Digits classify as Latin**, so a year keeps the brand's figures rather than
Noto's. Setting whole lines in Noto was rejected: Noto has Latin glyphs, so one
kanji would replace brand typography throughout the line.

Covered: mixed within a line, multiline with explicit breaks, Japanese
punctuation (`「」、。（）・ー`), wrapping of long unspaced runs by character, and
long and mixed titles (C24). A Latin-only string never loads the 4.5 MB CJK face.

### C09 — Missing glyph detection · **PASS**

**Rendering cannot answer this question**, which is the whole reason it needed
work. FreeType substitutes `.notdef` and returns an ordinary bitmap, so a
rendering-based check reports full coverage for every font — exactly what my
first probe did, reporting zero missing glyphs for Space Grotesk on katakana.

Detection parses the font's `cmap` directly, in stdlib, with no new dependency
(`rendering/glyphs.py`; formats 4, 6 and 12).
`test_coverage_is_read_from_the_cmap_not_from_rendering` pins the method: it
asserts `getmask("ク")` returns a non-empty bitmap *and* that the cmap says the
glyph is absent.

Renderer and validator share one implementation so they cannot disagree. They
briefly did: the validator reported an em dash inside a Japanese run as missing,
attributing the whole run to the undeclared Japanese face, while the renderer
correctly drew the dash with the Latin face — a timeline would have been refused
that renders fine. `test_an_em_dash_in_a_japanese_run_is_not_reported_missing`
pins the fix.

### C10 — Unrenderable text is rejected, not drawn · **PASS**

Refused in two places: `validate_timeline` reports
`overlay_text_has_unrenderable_characters` as an **error**, so a 76-second
render fails in milliseconds; and `render_overlay` raises `RenderError`, so
nothing slips past a caller that skipped validation. One deliberate override,
`allow_missing_glyphs`, exists for the diagnostic path that needs to *show* the
boxes.

```
RenderError: overlay 'jp' contains 8 character(s) that cannot be drawn:
ク ロ ノ ・ ト リ ガ ー. no Japanese face is declared for this style; set
japanese_font_family, or the role's japanese_family in channels/<id>/brand.yaml.
Rendering would produce replacement boxes, so the render was refused rather
than shipping unreadable text.
```

**This found an existing defect.** An M0.2 integration test rendered `日本語`
with no Japanese face and asserted success. The escaping claim it tested held;
the text was three replacement boxes and nothing said so. Now fixed.

Both faces are in the scene cache key (C28).

---

## Templates T01 to T08

### C11 — T01 Editorial opening · **PASS**

Title, optional subtitle, content pillar as the eyebrow, optional release
information, optional source label, and an optional full-frame scrim for sitting
over the primary subject's media. Six overlays at full dress.

Long-title handling is the measured stack (C23): elements are positioned from
text measured with the real font, so a title wrapping to two or three lines
pushes everything below it down.

### C12 — T02 Archival media showcase · **PASS**

| Requirement | How |
|---|---|
| Native 4:3 and widescreen | `archival_fit()` returns fit and bar width for any ratio |
| Aspect-ratio preservation | always `CONTAIN`; archival material is never cropped |
| Optional branded pillarboxing | the **scene background** under `CONTAIN`, reported as `pillarbox_color` |
| Title, Japanese title, year, platform | each optional; year and platform join as one line |
| Optional lower third | the existing component, unchanged and composable |
| Clean, unbranded presentation | `clean=True` emits **zero** overlays, still returns the fit |

4:3 in 16:9 gives 0.125 of the frame per bar — asserted arithmetically.

**Branded pillarboxing was first built as overlay panels and removed** (D-022).
An overlay anchors inside the safe area, so a bar-width panel at `MIDDLE_LEFT`
lands on the image rather than in the bar: plausible in the overlay list, wrong
on sight. The metadata block was rebuilt the way `lower_third` works — each line
carrying its own backing panel through its style — because a single shared panel
overlay drifted out of register with its own text.

Evidence: `review/m03/templates/T02-archival-showcase.png`, film scenes 2–3.

### C13 — T03 Comparative analysis · **PASS**

Heading, two labelled panels, optional notes per side. Each side's text colour is
chosen against **its own** panel, so two different panels each get a colour that
works. Independent fit is the shot's property; the template imposes nothing on
the media. The heading gets a backing panel only if it needs one.

**Changed in M0.3.1:** the right panel defaulted to vermilion, measuring 4.46:1
after blending and putting a warning on every comparison card ever built. Both
panels now default to text-bearing surfaces (C20); the card is clean.

### C14 — T04 Historical timeline · **PASS**

Heading, ordered dated events, labels, optional notes, explicit even or
proportional placement. Events are **sorted by year**, so the caller cannot
present history out of order.

**Even spacing draws no continuous axis.** Enforced in the drawing, not a
caption: a continuous rule with equal gaps asserts a uniform passage of time the
data does not support, so `EVEN` gets per-event ticks only and
`implies_chronology` records the mode.
`test_even_spacing_does_not_claim_chronology` asserts the axis overlay is absent.

Collision and overflow are computed from **measured** label widths, so they
reflect what will be drawn — including Japanese labels, a realistic source of
crowding here. Nine long-titled events produce `timeline_labels_collide`; two
produce nothing.

Evidence: `review/m03/templates/T04-historical-timeline.png`, film scene 5.

### C15 — T05 Annotated evidence · **PASS**

| Requirement | How |
|---|---|
| Source image or video | the shot beneath; the template transforms nothing |
| Heading | panelled, top-left |
| Annotation target coordinates | `SourceRect`, in **source-relative** fractions |
| Rectangular and circular highlights | `MarkShape.RECTANGLE` / `ELLIPSE` |
| Leader lines | badge to the mark's **edge**, solved analytically per shape |
| Numbered callouts | filled badges, number in the primary face |
| Explanatory text | numbered legend plus free text, panelled |

**Alignment under scaling is the substantive claim**, and it holds because the
mapping derives its geometry from the same ratio the renderer's fit modes use.
The same `SourceRect` maps to an identical frame *fraction* at 1920×1080 and
960×540 (asserted to 1e-4), and to different pixels under `CONTAIN` and `COVER`
— if those matched, the mapping would be ignoring the fit. A `COVER` fit that
pushes a target off-screen is reported as an error rather than drawn at the edge
as though visible.

**Two defects found by rendering the layer and looking at it:** the leader line
ran to the mark's *centre*, drawing a stroke across what was being highlighted
(the docstring said "edge", the code said `center`); and callout numbers were set
in Silkscreen, a pixel face, unreadable inside a small badge. Both fixed, the
first with a regression test that samples the mark's interior and asserts it is
clear.

No generalised drawing framework: two shapes, one leader style, one badge.

Evidence: `review/m03/templates/T05-annotated-evidence.png`, film scene 6.

### C16 — T06 Editorial quotation · **PASS**

Quote, attribution, optional source reference, decorative quote mark, readable
light and dark presentations. Set in the brand's **secondary** family — IBM Plex
Serif, or Noto Serif JP for Japanese — which is the signal distinguishing quoted
material from the channel's own commentary. Asserted on the resolved face, not
on configuration. The film uses the **light** presentation, at 12.97:1.

### C17 — T07 Chapter marker · **PASS**

Section title, optional number, optional subtitle, caller-supplied duration,
optional accent rule. Deliberately plainer than the title card: a chapter marker
interrupts the video, so it should be brief and quiet. **No mandatory
animation** — the overlay primitives' fade is available and nothing here
requires motion. Works with a title alone; `accents=False` drops the rule.

Evidence: `review/m03/templates/T07-chapter-marker.png`, film scene 8.

### C18 — T08 Closing composition · **PASS**

A concise closing statement, optional wordmark, optional background media, and a
full-bleed accent edge. **No subscription request**, and nothing in the template
can add one. The film's note reads "Technical and artistic specimen — not an
episode".

### C19 — Reusable components preserved, primitives not duplicated · **PASS**

The lower third and the caption style are unchanged components, composed by the
other templates rather than reimplemented. Every template emits `Overlay` lists
consumed by the existing compositing, safe-text and caching machinery —
`branding` imports `rendering`, never the reverse, so a template cannot become a
second rendering path (D-022). Where the renderer already satisfied a
requirement, the template is a thin composition layer: T02 and T05 emit overlays
plus a fit *recommendation* and transform no media.

---

## Layout correctness

### C20 — Palette retained, with semantic roles · **PASS**

The four base values are **unchanged**: `#DDA34B`, `#191D38`, `#EFE3CB`,
`#C94436`. Roles assigned per the brand direction (D-024):

| Surface | Background | Primary text | Secondary text | Accent |
|---|---|---|---|---|
| dark | deep indigo | parchment **12.97:1** | amber **7.39:1** | vermilion |
| light | parchment | indigo **12.97:1** | indigo **12.97:1** | vermilion |
| amber | amber | indigo **7.39:1** | indigo **7.39:1** | vermilion |

All three surfaces clear the **4.5:1 target**, not merely the floor. Amber text
on parchment is barred by role *and* fails measurement (1.75:1). Vermilion is
`DECORATIVE_ONLY` — rules, ticks, markers, annotation highlights, dividers —
because its best text contrast against anything is 3.79:1.

No palette value was altered. The supplementary-colour question is documented
for owner review (C33), not silently resolved.

**Two findings of the same class were fixed by applying roles:** timeline years
set in vermilion at 3.42:1, and a quotation's attribution in vermilion at
3.79:1 — the accent doing a text colour's job. `_accent_against` now excludes
decorative-only colours and requires the comfort threshold; on parchment nothing
qualifies, so a light card differentiates supporting text by *size*, which the
type scale already does.

### C21 — Computed contrast validation preserved · **PASS**

WCAG 2.1 relative luminance, thresholds adapted for video: floor 3.0:1 (error),
target 4.5:1 (warning), minimum size 2.2% of frame height, minimum 45 frames on
screen, reading-time check. Endpoints verified against the standard's own values
(black on white 21:1, identical colours 1:1, symmetric). Contrast is measured
against the **blend** under a translucent panel. Role and measurement are
separate gates; the stricter wins.

Every template is clean of errors *and* warnings —
`test_every_showcase_card_is_free_of_warnings_too` treats a warning on sample
content as a defect in the sample, since the fix is the content or the span, not
a weaker threshold.

### C22 — Safe-area rules · **PASS**

`safe_area()` returns the usable box; every card's text is asserted inside it by
**decoding the rendered PNG** and checking no non-background pixel falls outside
— not by re-reading the numbers the layout produced. Insets apply on both axes;
a zero inset is the whole frame; an absurd inset is refused.

### C23 — Layouts return actionable errors, never illegible text · **PASS**

| Finding | When |
|---|---|
| `timeline_labels_collide` | adjacent labels closer than 1.2% of frame width |
| `timeline_label_overflows_frame` | an outer label extends past the frame edge |
| `timeline_has_no_events` | a timeline with nothing on it |
| `annotation_target_off_screen` | the fit crops what a mark points at |
| `text_too_small` / `text_contrast_too_low` | below the hard floors |
| `panel_indistinguishable_from_background` | a panel that cannot be seen |

No path shrinks type to make crowded content fit. Stacking is measured, never
assumed.

### C24 — Layout stress coverage · **PASS**

Every case the assignment lists, as tests and as rendered evidence
(`review/m03/layout-stress-tests.png`):

| Case | Result |
|---|---|
| Long English titles | wraps, stack pushes down, no collision |
| Long Japanese titles | wraps by character, measured on Noto's metrics |
| Mixed-script titles | per-run faces, shared baseline |
| Multiline quotations | wraps, no error |
| Captions and lower thirds together | lower third lifted clear of the caption band; film scene 9 |
| Dense timeline labels | reports a collision |
| Missing optional metadata | every optional field absent, on every template |
| Different source aspect ratios | 4:3, 16:9, 1.33, 2.39 |
| Narrow annotation callouts | badge clamped inside the frame, leader to the edge |

The non-collision assertion measures each element's box with the real font and
checks adjacent boxes do not overlap, for all three title scripts.

### C25 — Complete visual showcase · **PASS**

**76.000 seconds** (2280 frames at 30 fps), inside the requested 60–90 band and
landing on a whole second so the duration assertion needs no tolerance. Ten
scenes, 52 overlays, built from the **real templates** — hand-placing overlays
would make the film a demonstration of itself.

| Scene | Demonstrates | Frames |
|---|---|---|
| 01 | editorial opening, over textured media | 240 |
| 02 | archival 4:3, branded bars, Japanese title | 240 |
| 03 | the same material, clean and unbranded | 150 |
| 04 | comparison | 240 |
| 05 | proportional historical timeline | 300 |
| 06 | annotated evidence | 300 |
| 07 | Japanese quotation, light surface, serif | 240 |
| 08 | chapter marker | 150 |
| 09 | lower third **and** burned-in captions together | 240 |
| 10 | closing | 180 |

Captions use the brand's own `caption_style` and mix Japanese and Latin — the
only place caption styling is proved end to end, since captions go through the
same text path as overlays.

Rendered at **both** profiles. Independent ffprobe of the final output:

```
resolution       1920x1080        decoded frames   2280  (expected 2280)
frame rate       30/1             duration         76.000 s
video            h264 yuv420p     audio            aac 48000 Hz 2 ch
file size        2 911 653 bytes  loudness         -15.9 LUFS, -13.9 dBTP
```

Both profiles validate with **zero errors and zero warnings**.

Every asset is generated from code in this repository;
`test_the_films_assets_are_all_generated` asserts it. Audio is a synthetic tone,
marked draft, with editorial notes stating it is not narration and not an
episode.

**One serious defect found by watching it.** The quotation rendered
cream-on-cream and was nearly invisible: the scene supplied a parchment panel
under a card that had computed parchment text for an **indigo** background.
Every contrast check passed, because every check was asked about the background
the template *declared* rather than the one it got. Fixed structurally — scenes
resolve their backing panel from the declared background, and an unbacked
background is refused rather than defaulted.

### C26 — Required visual review artifacts · **PASS**

`review/m03/`, assembled by `scripts/review_package.py`, exactly as specified:

```
review/m03/
├── showcase-preview.mp4            1 160.7 KiB
├── showcase-final.mp4              2 840.5 KiB
├── contact-sheet.png                 161.4 KiB
├── typography-specimen.png           351.6 KiB
├── palette-and-components.png        137.1 KiB
├── layout-stress-tests.png           231.5 KiB
├── templates/
│   ├── T01-title-card.png            T05-annotated-evidence.png
│   ├── T02-archival-showcase.png     T06-quote-card.png
│   ├── T03-comparison.png            T07-chapter-marker.png
│   ├── T04-historical-timeline.png   T08-end-card.png
│   └── component-lower-third.png
├── template-inventory.json             6.1 KiB
├── brand-report.json                   7.1 KiB
├── font-provenance.json                8.1 KiB
├── benchmark.json                      3.4 KiB
└── REVIEW.md                           3.7 KiB
```

**5.2 MiB** directory, **4.6 MiB** archive at
`review/polymation-m03-review.zip`. Generated media is git-ignored.

The three specimen sheets cover what a card gallery cannot: the type scale as a
*system* in both scripts with each role's backing font file; every colour pair
measured, including the ones the brand cannot use; and layouts under hostile
input.

**The palette sheet reproduced the defect it exists to catch** — the indigo
swatch was invisible on the indigo sheet — so swatches are outlined now.

Representative frames were extracted from the rendered film at every scene's
midpoint and inspected, which is how C25's quotation defect was found.

### C27 — The package is reproducible, portable and safe to send · **PASS**

```bash
uv run python scripts/review_package.py               # assemble + zip
uv run python scripts/review_package.py --skip-render # reuse existing renders
```

Rebuilds the project, re-renders both profiles, regenerates every sheet and
rewrites the archive.

**Nothing host-specific goes in.** No source media beyond the generated fixtures
already inside the renders, no credentials, no environment details, no absolute
paths from this host — the archive is meant to leave the machine, so anything
host-specific is a leak rather than context. Working fixtures and overlay
scratch directories are deleted before archiving.

Transfer instructions are in `REVIEW.md` and in the implementation report.

---

## Verification

### C28 — Cache invalidation is correct for every branding input · **PASS**

Measured, not argued:

| Change | Scenes reused | Scenes rebuilt |
|---|---|---|
| nothing | **10** | 0 |
| one template instance | 9 | **1** |
| a palette value | 0 | **10** |

The font dependency is verified as a **cache-key property**: each face
contributes its content SHA-256, and both the Latin and Japanese faces of every
text overlay are in the key, so changing a font file changes the key for every
scene that used it. Verified as a property rather than by editing the installed
package, which a benchmark must not do.

The provisional palette was restored after measuring, and the benchmark says so
in its own output.

### C29 — Benchmarks · **PASS**

`scripts/benchmark_showcase.py`, in a **fresh scratch workspace** — reusing a
warm one has produced misleading numbers twice in this project.

| Measurement | Value |
|---|---|
| Build project and generate assets | 2.91 s |
| Cold preview render (960×540) | 18.21 s |
| Cold final render (1920×1080) | 46.75 s |
| **Warm final, unchanged** | **0.71 s** |
| Final after editing one template | 21.69 s |
| Final after a palette change | 45.22 s |
| Output | 2280/2280 frames, 76.000 s, 2 911 653 B |
| Peak RSS (this process only) | 80.3 MiB |

The M0.2 reference-fixture benchmark still passes unchanged: 9/9 sync markers in
both channels, 0 discrepancies, −16.0 LUFS.

**Writing this found an API wart.** `rebuilt_count` existed only as a key in
`CacheStatistics.to_dict`, never as a property, so `getattr` returned the
default zero and the first run reported a working cache as broken. It is a
property now, with `corrupt_count` alongside.

### C30 — Tests, lint and both tiers · **PASS**

| Check | Result |
|---|---|
| Tests, host tier | **866 passed**, 0 failed, 0 errors, **0 skipped** — 178.4 s |
| Tests, pinned tier | **866 passed**, 0 skipped — 237.6 s (Python 3.12.16, FFmpeg 7.1.5, glibc 2.41) |
| New in M0.3.1 | **147 tests** (60 Japanese typography, 58 layouts, 28 film, +1 branding) |
| Real-FFmpeg integration tests | **48 executed**, none skipped |
| Lint | `ruff check .` → All checks passed |
| Format | `ruff format --check .` → 92 files already formatted |
| Diagnostics | `polymation doctor` → exit 0 |

Every guard added here has a test in the failing direction, per `CLAUDE.md` §4 —
the font audit, the glyph check, the collision check, the rule heuristic, the
panel-visibility check and the backing-panel resolver.

### C31 — Remote CI · **PARTIAL**

**This criterion corrects a reporting error of mine.**

M0.2's and M0.3's documentation stated "no green CI run" and "the workflow has
never completed a successful run". That was **false**:

| Run | Commit | Result | Date |
|---|---|---|---|
| 1 | `a80567a` | failure (defect in its own assertion step) | 2026-11-25 |
| 2 | `723bbb4` | **success** | 2026-11-25 |
| 3 | `b7d42b4` | **success** — all 27 M0.2 steps | 2026-11-25 |
| 4 | `84f74e5` | **success** — all 35 steps, including the five brand steps | 2026-12-04 |

I asserted the negative without ever checking, because I had no push
authorization and assumed nothing had been pushed. The owner had pushed.
`DEVELOPMENT_STATUS.md` gap M-10 is corrected.

**PARTIAL, not PASS, because the M0.3.1 commits are not pushed**, so no run
covers the work in this matrix. Pushing requires authorization I do not have.
Until then everything above is local verification in two tiers, and no claim is
made that CI passes for M0.3.1.

### C32 — Commercial architecture review, S0 · **PASS**

`docs/COMMERCIAL_READINESS.md`: the six requirements assessed against the code
with evidence, plus the S0–S7 planned roadmap. No code was written for it.

| Requirement | Status |
|---|---|
| R1 CLI-independent | satisfied — no library module imports the CLI |
| R2 per-customer brands | satisfied in structure; single-tenant in practice |
| R3 exportable artifacts | media yes, provenance no — needs an export manifest |
| R4 cost attribution | nothing exists, correctly; attach at first metered operation |
| R5 rights granularity | **not satisfied** — the substantive gap |
| R6 bundled resources | satisfied by construction **and now by a test** |

**R5 is a real conflict.** A `RightsBasis` answers where material came from, not
what may be done with it, and commercial rendering and standalone redistribution
are different permissions a licence can grant separately. Nothing in the schema
can express the difference, so a future product could ship an asset it had no
right to ship while every rights check passed. The correction — two
human-approved permission flags, never inferred — is documented and belongs to
whichever milestone first builds delivery.

**R6 is now enforced.** `test_no_font_is_ever_a_project_asset` builds the
showcase and asserts no asset, and no file under the project, is a font. Fonts
are a package resource; a project's asset collection is incapable of carrying
one, so an export built from it cannot leak one.

### C33 — Scope discipline, and the decisions left to the owner · **PASS**

Nothing from the explicit out-of-scope list was implemented: no M0.4 pilot, no
AI research, no script generation, no TTS, no image generation, no paid API, no
publishing, no website, no customer accounts, no cloud rendering, no payments,
no subscriptions, no commercial production jobs, no final logo artwork, no
renderer redesign.

The engine changes were three bug fixes and one API property, all in service of
the branding work: `scale_style` (D-021), the hairline-rule heuristic, the scaled
safe-area offset comparison, and `rebuilt_count`.

**Decisions requiring owner approval, recorded rather than taken:**

1. The palette remains provisional. If vermilion must carry text, the palette
   needs a fourth text-bearing colour — documented, not added.
2. The wordmark is set type, not artwork. A drawn mark is a commission.
3. Korean and Chinese coverage is out of scope; adding them is a decision.
4. R5's rights permission flags are a schema change awaiting a delivery
   milestone.
5. Whether to push M0.3.1 and obtain a CI run (C31).

### C34 — Human creative review · **NOT EXECUTED**

**And it must stay that way until the owner has reviewed the artefacts.**

No human has looked at the film, the cards or the specimen sheets. Every verdict
above is technical. A frame-exact, conforming, contrast-checked render is not an
editorial or artistic approval, and nothing in this repository claims otherwise:
the film's closing card reads "not an episode", its editorial notes say the copy
is representative rather than researched, `provisional: true` is still set on the
channel, and publication readiness is reported as `null` everywhere.

The review package exists so this criterion *can* be executed. It cannot be
executed by me.

---

## Summary

| Verdict | Count | Criteria |
|---|---|---|
| **PASS** | 32 | C01–C30, C32, C33 |
| **PARTIAL** | 1 | C31 — no CI run covers the M0.3.1 commits |
| **FAIL** | 0 | — |
| **NOT EXECUTED** | 1 | C34 — human creative review |

**M0.3 is not closed.** Automated testing cannot close it: C34 is outstanding by
design, and C31 depends on a push I am not authorized to make.
