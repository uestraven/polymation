# M0.3 acceptance criteria — the derived 17 (superseded)

> **Superseded by [`ACCEPTANCE_CRITERIA_M03.md`](ACCEPTANCE_CRITERIA_M03.md),
> which has 34 criteria.** Kept because it is the matrix M0.3 was actually
> evaluated against, and because two of its verdicts were wrong in ways worth
> preserving rather than editing away: C12 marked CJK coverage PARTIAL (now
> closed — see C07–C10 in the new matrix) and C16 claimed CI had no green run,
> which was false at the time it was written (see C31).
>
> No formal M0.3 specification was supplied; these seventeen criteria were
> derived from the scope in `PROJECT_PLAN.md`. The M0.3.1 assignment asked for a
> 34-criterion matrix with specific numbering, which the new file provides.


**Evaluated:** 2026-12-04
**Verdict:** 15 PASS, 2 PARTIAL (C12 CJK coverage, C16 CI has no green run), 0 FAIL, 0 NOT EXECUTED.

M0.1's matrix is in [`ACCEPTANCE_CRITERIA.md`](ACCEPTANCE_CRITERIA.md) and M0.2's
in [`ACCEPTANCE_CRITERIA_M02.md`](ACCEPTANCE_CRITERIA_M02.md). Both are unchanged
except where noted in C14, which fixes a latent M0.2 defect.

**No formal M0.3 specification was supplied.** The criteria below are derived
from the scope recorded in [`PROJECT_PLAN.md`](PROJECT_PLAN.md) — "a template
layer consuming `ChannelBrand`; title, lower-third, quote, comparison and end
cards; typography system with a resolved font dependency …; safe-area and
legibility rules; caption styling" — plus the standing project constraints. They
are stated here so the boundary is checkable rather than asserted.

**Caveat applying to everything below:** this is **local** validation, in two
tiers reported separately. The GitHub Actions workflow has never completed a
successful run; the M0.3 steps have never executed remotely. No claim is made
that CI passes.

| Tier | Interpreter | FFmpeg | How |
|---|---|---|---|
| **Host** | Python 3.11.4 (Linuxbrew) | 9.1 | `scripts/verify.sh` |
| **Pinned** | Python 3.12.16 (container) | 7.1.5 | `scripts/verify-python312.sh` |

---

## C01 — The font dependency is resolved · **PASS**

The three brand families are vendored in-package under
`src/polymation/branding/fonts/` (632 KiB, 7 font files, 3 licences), so they
resolve wherever the package is installed — including CI, which has no system
fonts.

```
$ polymation brand fonts
Brand typography — polymation
  Space Grotesk bold -> SpaceGrotesk-Bold.otf (vendored)
  Space Grotesk medium -> SpaceGrotesk-Medium.otf (vendored)
  Space Grotesk regular -> SpaceGrotesk-Regular.otf (vendored)
  IBM Plex Serif regular -> IBMPlexSerif-Regular.otf (vendored)
  Silkscreen bold -> Silkscreen-Bold.ttf (vendored)

  Every role resolves to a real brand face; renders represent brand typography.
```

Decision recorded as D-020, which amends `CLAUDE.md` §6 with a narrow, written
exception for redistributable fonts. Before M0.3 every overlay said "NOT the
brand font"; it no longer does, because it no longer is one.

Tests: `test_the_three_proposed_families_are_vendored`,
`test_a_brand_face_resolves_to_the_vendored_file`,
`test_every_brand_role_resolves_without_substitution`.

## C02 — Vendored fonts are correctly licensed, provably · **PASS**

Each family ships its own `OFL.txt` beside the font files, and
`audit_vendored_fonts()` fails if a declared face is missing **or** a family
lacks its licence text. `polymation brand fonts` exits 3 on a failed audit, and
CI runs it.

The guard is itself tested in the failing direction
(`test_the_audit_can_actually_fail`), per `CLAUDE.md` §4 — a guard that cannot
fail is not a guard. Also tested: every licence file contains real OFL text, and
every vendored file actually loads as a font rather than merely existing
(`test_vendored_fonts_are_real_readable_font_files`).

## C03 — Typography is a scale, not call-site numbers · **PASS**

Eleven roles in `TYPE_SCALE`, each a fraction of frame height with a weight and
a family *role* (`primary` / `secondary` / `accent`) resolved through
`channels/<id>/brand.yaml`. No template passes a pixel size.

Tested: every role has an entry; sizes are proportional to frame height at
arbitrary heights; the scale is ordered sensibly (wordmark > title > subtitle >
… > footnote); every role clears the legibility size floor even at the preview
profile; family roles come from configuration, and an unknown role falls back to
`primary` rather than crashing.

## C04 — Quoted material is typographically distinct · **PASS**

`TypeRole.QUOTE` and `ATTRIBUTION` map to the `secondary` family role — IBM Plex
Serif — so quoted material is visually separable from the channel's own
narration. Asserted on the resolved face, not on configuration
(`test_quotes_use_the_secondary_face`, `test_the_quote_card_uses_the_serif`).

## C05 — All five cards exist and emit overlays · **PASS**

`title_card`, `lower_third`, `quote_card`, `comparison`, `end_card`, each
returning a `TemplateResult` with overlays, findings, background colour and
contrast measurements.

```
$ polymation brand templates --output build/brand-cards-m03
  title_card      3 overlay(s)  0 error(s)  0 warning(s)
  lower_third     3 overlay(s)  0 error(s)  0 warning(s)
  quote_card      3 overlay(s)  0 error(s)  1 warning(s)
  comparison      7 overlay(s)  0 error(s)  2 warning(s)
  end_card        4 overlay(s)  0 error(s)  0 warning(s)
  Rendered 6 card(s) to build/brand-cards-m03
```

The three warnings are measurements of the provisional palette and the sample
copy, not defects — see C09. Every template is covered by `SAMPLE_CONTENT`, so a
card added without sample content fails a test
(`test_every_template_is_covered_by_the_showcase`).

## C06 — Templates consume `ChannelBrand` only · **PASS**

No template hardcodes a colour or a family. Tested by walking every overlay of
every template and asserting each font family is one of the brand's and each
colour is a `palette:` reference or a hex value the palette actually contains
(`test_templates_use_only_brand_families`,
`test_templates_use_only_palette_colours`).

Templates emit `Overlay` lists rather than flattened images, so they ride the
existing compositing, safe-text and caching machinery. The dependency runs one
way — `branding` imports `rendering`, never the reverse.

## C07 — Safe-area rules are computed and enforced · **PASS**

`safe_area(width, height, inset)` returns the usable box; every card's text is
asserted to fall inside it by **decoding the rendered PNG** and checking that no
non-background pixel lies outside the safe box
(`test_card_text_stays_inside_the_safe_area`) — not by re-reading the numbers
the layout code produced.

Tested: insets apply on both axes, a zero inset is the whole frame, and an
absurd inset is refused rather than producing a negative box.

## C08 — Legibility is checked, not assumed · **PASS**

`branding/legibility.py` turns the editorial standard's "legible at phone size"
into five finding kinds with explicit thresholds:

| Check | Threshold | Severity |
|---|---|---|
| Contrast | below 3.0:1 | error |
| Contrast | below 4.5:1 | warning |
| Size | below 2.2% of frame height | error |
| On screen | below 45 frames (1.5 s) | warning |
| Reading time | less than twice the read time | warning |

WCAG 2.1's relative-luminance formula, with thresholds adapted for video.
Endpoints verified against the standard's own values: black-on-white is 21:1,
identical colours are 1:1, and the ratio is symmetric.

Each finding kind has a test that produces it and the legible case has a test
that produces nothing. No template emits an error, and
`polymation brand templates` exits 3 if one ever does.

Contrast is measured against the **blend** when a panel is translucent, because
a panel at 88% does not present its own colour to the text above it
(`test_a_translucent_panel_lowers_measured_contrast`).

## C09 — Palette findings are reported, not silently fixed · **PASS**

```
$ polymation brand contrast
  [FAIL]    parchment_cream on crt_amber           1.75:1
  [FAIL]          vermilion on crt_amber           2.16:1
  [warn]          vermilion on parchment_cream     3.79:1
  ...
  vermilion          -> palette:parchment_cream     3.79:1
```

Two real findings about the **provisional** palette, both measured:

- **amber on cream is 1.75:1** — illegible, so no template will ever choose it;
- **vermilion's best available text is 3.79:1** — below the 4.5:1 target, so the
  comparison card's vermilion panel carries a warning (4.46:1 after blending).

These are limits of the palette, which the owner has not yet approved. Nothing
auto-corrects a brand colour. Templates choose *text* per surface via
`best_text_colour_for`, which is tested to actually return the best available
option rather than a plausible one.

## C10 — Caption styling exists and is derived from the brand · **PASS**

`caption_style(brand)` returns the `TextStyle` the burn-in path consumes, on a
72%-opacity panel. Tested to clear both the contrast target and the size floor
after blending (`test_the_caption_style_is_high_contrast`,
`test_the_caption_style_clears_the_size_floor`). The lower third is positioned
to clear the caption band by default, so the two never overlap.

## C11 — The brand can be reviewed by eye · **PASS**

`polymation brand templates --output DIR` writes one 1920×1080 PNG per card plus
a 1920×1620 contact sheet, using the same overlay rendering a real render uses —
so what is reviewed is what renders. Six files, 24–43 KiB each.

This exists because a template layer reporting "7 overlays, 0 errors" has not
been reviewed, and because **two layout defects were found only by rendering a
card and looking at it**, having passed every programmatic check:

1. a wrapped two-line title drawn through by its subtitle, because the gap was
   sized for one line — fixed by measuring text with the real font
   (`measure_role`) and stacking from measurements (`_stack_offsets`), with a
   regression test (`test_a_wrapped_title_does_not_collide_with_its_subtitle`);
2. the comparison card's indigo panel invisible on an indigo background, so its
   labels appeared to float — fixed by `_panel_against` and reported by
   `check_panel_visible`, tested in both directions.

Rendered output is asserted on decoded pixels: a card is not a flat fill, and it
is at the profile's resolution.

## C12 — Glyph coverage · **PARTIAL**

Latin-1, Greek and Cyrillic are covered by the vendored faces. **CJK is not.**
Japanese text renders as tofu boxes, which is a real limitation for a channel
about Japanese media.

Noto Sans JP is OFL-licensed and would qualify under D-020, but at 9.4 MB per
face it was kept as an install step rather than vendored, per the owner's
approved font decision. Installing it fixes the gap with no code change and
automatically invalidates every cached scene, because the font checksum is in
the cache key. Marked PARTIAL rather than PASS, and tracked as gap M-5.

## C13 — No new dependency, no network, no cost · **PASS**

M0.3 added **no runtime dependency**: the same 21 free open-source packages as
M0.1 and M0.2, all pinned in `uv.lock`. No paid API, no credential, no metered
service. **$0.00.** Nothing in `branding/` performs I/O beyond reading the
vendored font files and writing PNGs the operator asked for. The test suite
requires no network.

The fonts are committed, so no download happens at build or run time — which is
part of why vendoring was chosen (D-020).

## C14 — A latent M0.2 typography defect was found and fixed · **PASS**

M0.2 scaled overlay *offsets* between profiles but not font sizes, padding or
line spacing. The same overlay occupied **13.1% of frame height at final and
44.8% at preview**, so preview was not the faithful stand-in M0.2's
documentation claimed.

Fixed by `scale_style` in `rendering/overlays.py`, which scales every pixel
quantity in a style together. Verified at 13.1% in both profiles, and pinned by
`test_cards_render_identically_in_proportion_at_both_profiles`, which renders
every card at both profiles and asserts equal frame fractions. Recorded as
D-021 and as a `CLAUDE.md` §2b invariant.

Disclosed here rather than quietly corrected: M0.2's acceptance matrix claimed
offsets scaled between profiles, which was true, in a section that implied
preview fidelity, which was not.

## C15 — Tests, lint and both tiers · **PASS**

| Check | Result |
|---|---|
| Tests, host tier | **719 passed**, 0 failed, 0 errors, **0 skipped** — 143.8 s |
| Tests, pinned tier | **719 passed**, 0 failed, 0 errors, **0 skipped** — 195.8 s |
| New in M0.3 | **69 tests** in `tests/test_branding.py` |
| Real-FFmpeg integration tests | **48 executed** (41 before M0.3), none skipped |
| Lint | `ruff check .` → All checks passed |
| Format | `ruff format --check .` → 81 files already formatted |
| Diagnostics | `polymation doctor` → exit 0 |

The pinned tier confirms the point of vendoring: inside the container, with no
system fonts at all, every face resolves to
`/work/src/polymation/branding/fonts/…` and the "NOT the brand font" warning is
gone.

## C16 — CI covers the branding layer · **PARTIAL**

Five steps added before the M0.2 section of `.github/workflows/ci.yml` (31 steps
total): the licensing audit, a gate asserting no role falls back to a substitute,
the palette contrast report, building and rendering every card, and artefact
upload so the cards are reviewable from a run.

The fallback gate's logic was verified locally in all three directions — all
resolved → exit 0, a planted fallback → exit 1, a failing audit → exit 1.

**PARTIAL because the workflow has never completed a successful run.** The M0.3
steps have never executed remotely. Per `CLAUDE.md` §9, no claim is made that CI
passes; this is tracked as gap M-10.

## C17 — Scope was not exceeded · **PASS**

M0.3 only. No M0.4 work: no pilot project, no episode, no publishing path, no
approval command, no animated templates, no automatic colour correction. The
brand values in `channels/polymation/` remain flagged `provisional: true`, and
the tooling still says so — the palette and wordmark are owner decisions that
have not been made.

What *was* resolved is the typography, which is what the milestone authorized;
`channels/polymation/brand.yaml` now documents which parts are settled and which
are not, rather than flagging the whole file uniformly.
