# M0.3.2 — status at the stopping point

**Stopped:** 2026-12-04, at the owner's request ("find an early stopping point").
**Commits:** `5fcec52`, `d28036b` on `main`, **2 ahead of `origin/main`, unpushed**.
**Tree:** clean. **Suite:** 909 passed, 0 skipped, in both tiers.

This file exists so the milestone can be resumed without re-deriving where it
got to. Delete it when M0.3.2 closes.

---

## Acceptance matrix D01–D15, as it stands

| ID | Requirement | State | Evidence / what remains |
|---|---|---|---|
| D01 | Existing technical baseline verified | **PASS** | 866 tests reproduced before any change; CI run 5 on `bd30eb7` green (40/40 steps) |
| D02 | Approved palette implemented exactly | **PASS** | `test_the_approved_palette_is_implemented_exactly` pins all five values plus white |
| D03 | Approved tagline implemented | **PASS** | "Games • Anime • Nerd Culture" in `brand.yaml`, pinned by test |
| D04 | Previous active direction superseded | **PASS** | Replaced; preserved at `channels/polymation-classic/` with `deprecated: true`, still loads and renders (D-025) |
| D05 | Revised editorial standards documented | **PASS** | `EDITORIAL_STANDARD.md` §1/§5/§6 rewritten; both voices quoted; principles updated |
| D06 | Imagery-first template capabilities | **PASS** | All eight templates take imagery; scrim and veil primitives (D-026); two large media regions in T03; per-event thumbnails in T04 |
| D07 | Existing typography support preserved | **PASS** | Same three Latin families; rescaled, not replaced |
| D08 | Japanese typography preserved | **PASS** | `japanese_is_resolved` true; Noto Sans JP / Noto Serif JP untouched |
| D09 | Layout and contrast validation preserved | **PASS** | Every template renders with 0 errors and 0 warnings; all surfaces clear 4.5:1; veil guarantees 6.4:1 over any imagery |
| D10 | Preview/final composition equivalence | **PASS** | Pre-existing cross-profile tests still pass; D-021 intact |
| D11 | Relevant cache invalidation verified | **PASS** | Palette change rebuilds 10/10 showcase scenes, reuses 0; font dependency is a cache-key property |
| D12 | Existing regression suite passes | **PASS** | 909 passed, 0 skipped, host and pinned |
| D13 | Creative review package prepared | **PASS** | `review/m032/` — 10 artefacts plus 2 blocked notes |
| D14 | Meaningful imagery-based specimen | **OUTSTANDING** | **Blocked: no approved imagery supplied.** Correct per the assignment's own instruction |
| D15 | Human creative review completed | **NOT EXECUTED** | Requires the owner. Cannot be executed by an agent |

**13 PASS · 1 OUTSTANDING (D14) · 1 NOT EXECUTED (D15).**

## What is outstanding, and why

**D14 is blocked on creative inputs, not on engineering.** Three required
inputs are missing:

| Input | What is needed |
|---|---|
| `subject_imagery` | One striking still or clip for the opening hook, 16:9 or larger |
| `gameplay_or_anime_media` | Material to show unbranded at its native aspect ratio; 4:3 welcome |
| `annotation_subject` | A still with a specific detail worth pointing at |

Optional and also absent: a comparison pair, closing imagery, narration, music.

```bash
polymation brand specimen <project>    # exits 3 while anything required is missing
```

Rights must be reviewed and **approved by a human** before material appears in a
specimen.

## Work not reached in this milestone

Not blocked — simply not done before stopping. None of it affects the matrix
above.

1. **Documentation sweep.** `README.md`, `ARCHITECTURE.md`, `COMPOSITION.md`,
   `DEVELOPMENT_STATUS.md` and `PROJECT_PLAN.md` still describe the M0.3.1
   brand. `DECISIONS.md` (D-025, D-026) and `EDITORIAL_STANDARD.md` are current.
2. **CI steps for M0.3.2.** The workflow still asserts the M0.3.1 brand. It will
   fail on the colour-role change if pushed — `brand contrast` output and the
   fallback gate reference the old palette. **Fix this before pushing.**
3. **The M0.3.1 showcase film.** `brand_film.py` was updated for colour roles
   and still builds, but its scenes are not redesigned for imagery-first
   composition and it has not been re-rendered since the palette changed.
4. **`polymation brand showcase` / `review_package.py` (M0.3.1)** were not
   re-run against the new brand.
5. **A formal M0.3.2 implementation report.** The two commit messages carry the
   detail.

## Resuming

```bash
git log --oneline 5fcec52~1..HEAD     # what this milestone did
uv run python scripts/review_package_m032.py
uv run polymation brand specimen
cat review/m032/REVIEW.md
```

Start with item 2 above if a push is intended; item 1 otherwise.
