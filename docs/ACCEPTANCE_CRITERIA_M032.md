# M0.3.2 acceptance criteria — D01 to D15

**Evaluated:** 2026-12-05
**Verdict:** 13 PASS, 0 FAIL, 1 OUTSTANDING (D14, blocked on creative inputs), 1 NOT EXECUTED (D15, human review).

M0.3's matrix is in [`ACCEPTANCE_CRITERIA_M03.md`](ACCEPTANCE_CRITERIA_M03.md)
(C01–C34) and remains valid: M0.3.2 changed the brand, not the engine.

**Caveat on CI:** the workflow has five runs, four green, the latest on the
M0.3.1 commit `bd30eb7` (40/40 steps). The M0.3.2 steps — seven new ones — have
been verified locally in both directions but have not executed remotely.

| Tier | Interpreter | FFmpeg | How |
|---|---|---|---|
| **Host** | Python 3.11.4 (Linuxbrew) | 9.1 | `scripts/verify.sh` |
| **Pinned** | Python 3.12.16 (container) | 7.1.5 | `scripts/verify-python312.sh` |

---

## D01 — Existing technical baseline verified · **PASS**

Verified before any change, as §4 requires.

| Check | Result |
|---|---|
| Reported baseline | 866 tests — **reproduced exactly** |
| Branch / tree | `main`, clean |
| Remote CI | run 5 on `bd30eb7` **succeeded**, 40/40 steps |

Preserved and still passing: project schemas, frame-exact timeline, the FFmpeg
rendering engine, scene-level caching, font management, Japanese support, media
rights tracking, all eight templates, and the whole regression suite. No part of
the rendering architecture was rebuilt.

## D02 — Approved palette implemented exactly · **PASS**

```
arcade_purple   #8155F5      midnight_black  #14112B
electric_cyan   #28DEF4      white           #FFFFFF  (permitted as neutral text)
anime_pink      #FF4F92
power_yellow    #FFD447
```

No value was altered. `test_the_approved_palette_is_implemented_exactly` pins
all five, `test_no_colour_was_silently_added_or_dropped` pins the set, and a CI
gate fails on a one-digit drift — verified by planting one.

The palette is now a **named mapping** rather than model fields (D-025), which
is what allowed the replacement at all: the old names were baked into the
schema.

## D03 — Approved tagline implemented · **PASS**

`Games • Anime • Nerd Culture`, in `channels/polymation/brand.yaml`, pinned by
test and by the CI gate.

## D04 — Previous active creative direction superseded · **PASS**

Replaced, and **preserved for reproducibility** at
`channels/polymation-classic/` with `deprecated: true` and a note saying what
replaced it. It still loads *and* resolves every colour role, so pre-M0.3.2
renders remain reproducible rather than merely parseable — asserted by test and
by a CI gate.

## D05 — Revised editorial standards documented · **PASS**

`EDITORIAL_STANDARD.md` §1, §5 and §6 rewritten: **entertainment first,
education through entertainment**. The rejected and preferred narration voices
are quoted side by side, because the difference is easier to show than specify,
and §5 states plainly what a conversational register does *not* license — a date
is still sourced, an invented anecdote is still invented, "the first game to do
this" still needs evidence, and opinion must be audible as opinion.

§6 is inverted to imagery-first, with the owner's "avoid" list recorded as
rules. `editorial.yaml` gains `entertainment` and `enthusiasm`; accuracy and
meaningful analysis are untouched.

## D06 — Imagery-first template capabilities implemented · **PASS**

A palette swap alone changed nothing the owner objected to — the first render
with the new colours was still a restrained slide with an empty background. So:

| Template | Imagery capability |
|---|---|
| T01 opening | full-bleed subject, gradient scrim, bold bottom-left type |
| T02 media showcase | native aspect ratio, branded pillarbox, `clean=True` for no overlays |
| T03 comparison | **two** large media regions, 45.5% × 62% each |
| T04 timeline | per-event thumbnails |
| T05 annotated evidence | imagery dominant; marks in the brand accents |
| T06 quotation | background imagery with a veil |
| T07 chapter marker | appears over imagery rather than interrupting |
| T08 closing | final image with a veil |

Two primitives make it work (D-026). A **scrim** is a full-frame panel with an
eased alpha ramp, for text anchored low. A **veil** is a flat dim, for centred
text — because a bottom-up gradient protects the bottom of the frame and centred
text is not there, which is exactly what the quote, chapter and closing cards
did on their first render over imagery.

Imagery is *supported, not required*: every template still renders clean with
none, which §6 T02 explicitly asks for.

## D07 — Existing typography support preserved · **PASS**

The same three Latin families, **rescaled rather than replaced** (§7: no new
families without a demonstrated creative requirement). Titles 0.072 → **0.112**
of frame height and medium → **bold**, tracked tight; supporting roles grew
less, so the hierarchy is steeper. Every role still clears the 2.2% size floor
at the preview profile.

Text padding had to change with it: at 0.40 of font size it put 48px of dead air
around a 121px title and split the opening's stack in half.

## D08 — Japanese typography preserved · **PASS**

`japanese_is_resolved` is true; Noto Sans JP and Noto Serif JP are untouched,
every role declares a Japanese companion, and the 60 Japanese typography tests
pass unchanged. The type specimen in `review/m032/typography.png` shows every
role in both scripts.

## D09 — Layout and contrast validation preserved · **PASS**

All nine layouts render with **0 errors and 0 warnings**. All surfaces clear the
4.5:1 target. The checks were not relaxed — they got stricter:

- `guaranteed_contrast_over_veil` computes against the brightest image possible,
  giving a floor that holds over **any** imagery: 6.4:1 for white text at 0.68
  opacity. Contrast over imagery previously could not be checked at all.
- Text-bearing versus decorative is now **derived by measurement**, and on the
  superseded palette the derivation independently reproduces D-024's
  hand-written conclusion.

**Two pre-existing defects were exposed and fixed.** A comparison heading's
contrast was checked against a hardcoded colour at a fixed opacity rather than
the panel it sits on — so the reported figure was for a surface the text was not
on, and for a panel even when it had none. And the safe-area offset guard
assumed a centre anchor while being applied to all nine, so it warned about
every edge-anchored overlay comfortably inside the frame.

## D10 — Preview and final composition equivalence preserved · **PASS**

D-021 intact: the cross-profile tests that compare rendered frame fractions at
both profiles pass unchanged, including the Japanese one. The showcase timeline
validates clean at both profiles under `--strict`.

## D11 — Relevant cache invalidation verified · **PASS**

Measured end to end in a fresh scratch workspace:

| Change | Scenes reused | Scenes rebuilt |
|---|---|---|
| a palette value | **0** | **10** |
| nothing | 10 | 0 |

The font dependency remains a cache-key property: each face contributes its
content SHA-256.

**One stale test was silently asserting nothing.**
`test_changing_the_brand_changes_the_key` edited a palette *field* that no
longer exists, so the brand never changed and the key correctly stayed equal. It
now edits the mapping and asserts the edit took effect before comparing.

## D12 — Existing regression suite passes · **PASS**

| | Host (3.11.4 / FFmpeg 9.1) | Pinned (3.12.16 / FFmpeg 7.1.5) |
|---|---|---|
| Tests | **909 passed, 0 skipped** — 206.8 s | **909 passed, 0 skipped** — 255.3 s |

Lint and format clean across 95 files. 42 tests are new in M0.3.2; the 866 that
existed before all still pass, several with re-derived geometry because the
opening moved from centre-anchored to bottom-anchored — re-derived, not relaxed.

Rendered evidence: the showcase film re-renders at 2280/2280 decoded frames,
76.000 s, and decoded frames confirm the new palette is in the video (`#120D28`
≈ midnight black, `#7E52F1` ≈ arcade purple, after yuv420p rounding).

## D13 — Creative review package prepared · **PASS**

`review/m032/`, assembled by `scripts/review_package_m032.py`:

```
brand-specification.json   opening.png              contact-sheet.png
palette.png                media-showcase.png       REVIEW.md
typography.png             comparison.png           specimen-preview.mp4.BLOCKED.md
                           annotated-evidence.png   specimen-final.mp4.BLOCKED.md
                           closing.png
```

Every PNG carries a notice band stating that its imagery is a generated gradient
and **not** gameplay, not anime, and not evidence of creative quality.
`REVIEW.md` leads with that distinction rather than footnoting it. The notice is
a band *below* the frame because burning it into the corner covered the
annotation legend and the archival metadata — obscuring the composition it was
labelling.

## D14 — Meaningful imagery-based specimen · **OUTSTANDING**

**Blocked on creative inputs, and correctly so.** §9 forbids presenting
synthetic geometric fixtures as evidence of creative quality, and nothing in
this repository can generate gameplay or anime material. A specimen rendered
from gradients would have had the right name, duration and resolution and been
worthless.

Three required inputs are missing:

| Input | What is needed |
|---|---|
| `subject_imagery` | One striking still or clip for the opening hook, 16:9 or larger |
| `gameplay_or_anime_media` | Material to show unbranded at its native aspect ratio; 4:3 welcome |
| `annotation_subject` | A still with a specific detail worth pointing at |

Optional and also absent: a comparison pair, closing imagery, narration, music.
Narration may be a synthetic tone, but a specimen built with one must say so and
is not evidence about the channel's voice.

```bash
polymation brand specimen <project>    # exits 3 while anything required is missing
```

Readiness is **computed**, not asserted: `branding/specimen.py` declares each
beat's requirement and checks a project's assets against it. Material whose
rights nobody has approved does not satisfy a requirement — a basis is a claim
about provenance, never a permission.

A CI step asserts the two specimen videos are **absent** and their blocked notes
present, so nothing can quietly start faking them.

## D15 — Human creative review completed · **NOT EXECUTED**

**And it must stay that way until the owner reviews the artefacts.** No human
has seen the redesigned templates, the palette in use, or the typography
specimen. Every verdict above is technical, and the whole point of this
milestone was to make Polymation exciting to watch — which no test can measure.

`review/m032/` exists so this criterion *can* be executed. It cannot be executed
by me.

---

## Summary

| Verdict | Count | Criteria |
|---|---|---|
| **PASS** | 13 | D01–D13 |
| **OUTSTANDING** | 1 | D14 — blocked on approved imagery |
| **FAIL** | 0 | — |
| **NOT EXECUTED** | 1 | D15 — human creative review |

**M0.3.2 is technically complete and creatively unapproved.** Both outstanding
items are outstanding by design: D14 needs material only the owner can supply,
and D15 needs judgement only the owner can make.

## Still provisional

- The **wordmark** is set type — the channel name in Space Grotesk Bold.
  Final logo artwork is a separate creative deliverable and was explicitly not
  designed here.
- All **copy** in every artefact is representative placeholder text.
- `provisional: true` remains set on the channel, because of the wordmark.

## Decisions for the owner

1. **The colour role assignment.** The palette is approved; which colour fills
   which role is a judgement the code now reads from configuration. Worth
   reviewing in `palette.png`.
2. **Supply imagery** so D14 can close.
3. **The wordmark** — a commission, not a code change.
4. **Rights granularity** (`COMMERCIAL_READINESS.md` R5), unchanged from M0.3.1
   and still worth deciding before any delivery milestone.
5. **Whether to push M0.3.2** and obtain a CI run for it.
