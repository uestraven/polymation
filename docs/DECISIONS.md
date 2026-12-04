# Architectural decisions

Each entry records the decision, why it was taken, what else was considered, and
what it costs. Decisions are appended, not rewritten; a reversal gets a new
entry that supersedes the old one.

---

## D-001 — Versioned JSON manifests as the authoritative project state

**Date:** 2026-11-25 · **Status:** accepted (M0.1)

**Decision.** A video project's state lives in readable JSON files inside its own
directory, each carrying an explicit `schema_version`. There is no database.

**Rationale.** Project state is edited by humans as much as by code — a brief, a
script, a rights note. JSON in a directory is inspectable with any editor,
diffable, trivially backed up, and survives the tooling that wrote it. The
milestone also forbids SQLite, and nothing about M0.1's access patterns needs
one: a handful of projects read whole.

**Alternatives considered.**
- *SQLite.* Better for cross-project queries and atomic multi-document writes.
  Rejected: forbidden for M0.1, and it makes manual inspection and hand-editing
  much worse for the dominant use case.
- *YAML for everything.* More pleasant to hand-write. Rejected for project data:
  YAML's implicit typing is a hazard for machine-written records. YAML is used
  only for channel configuration, which is hand-written and never written by
  code.

**Consequences.** Cross-project queries mean reading every manifest (fine at this
scale). Multi-document writes are not atomic as a set — each file is written
atomically, but a crash between two writes can leave documents inconsistent,
which the validator detects. A future index would have to be derived, never
authoritative.

---

## D-002 — Version-check stored documents before parsing them

**Date:** 2026-11-25 · **Status:** accepted (M0.1)

**Decision.** `read_document` calls `Model.assert_readable_version(payload)` on
the raw decoded dict before `model_validate`.

**Rationale.** A document written by a future build would otherwise fail as a
cascade of field errors that never mention the real cause. Checking the declared
version first yields one actionable sentence naming the found version, the
supported versions, and the remedy.

**Alternatives considered.** Relying on the `schema_version` field validator
alone. Rejected: it fires inside a `ValidationError` alongside unrelated field
errors, burying the signal.

**Consequences.** Two validation passes over the payload — negligible. Each
document class must declare `DOCUMENT_KIND` and `SUPPORTED_SCHEMA_VERSIONS`.

---

## D-003 — Project identifiers are assigned once, never derived from the title

**Date:** 2026-11-25 · **Status:** accepted (M0.1)

**Decision.** `project_id` is `YYYYMMDD-<slug≤40>-<6 hex>`, generated at creation
and persisted. The title's slug is stored separately and may change freely.

**Rationale.** The milestone requires identifiers stable across title changes.
Embedding the date and slug keeps directory names human-readable; the random
suffix prevents collisions between two projects created the same day from the
same title. Because the identifier is persisted rather than recomputed, renaming
a video cannot move or rename its project.

**Alternatives considered.**
- *UUID4.* Perfectly stable, completely unreadable in a directory listing.
- *Pure slug.* Readable, but collides, and invites re-derivation on rename —
  exactly the failure mode being avoided.

**Consequences.** Identifiers are long. Two identical titles on the same day
produce near-identical directory names distinguished only by suffix. The random
suffix makes identifiers non-reproducible, so tests pass an explicit
`--project-id` or `suffix`.

---

## D-004 — No database, and no cross-project index yet

**Date:** 2026-11-25 · **Status:** accepted (M0.1)

**Decision.** `polymation list` reads every manifest from disk. No index, no
cache.

**Rationale.** Correct by construction and impossible to leave stale. At the
expected scale (tens to low hundreds of projects) the cost is immeasurable.

**Alternatives considered.** A JSON index file. Rejected: a second source of
truth that can disagree with the manifests, for no benefit at this scale.

**Consequences.** Listing is O(projects) with a file read each. If that ever
matters, a *derived* index can be added — never an authoritative one.

---

## D-005 — Content-based media detection, with a stdlib WAV path before ffprobe

**Date:** 2026-11-25 · **Status:** accepted (M0.1)

**Decision.** Format detection tries Pillow, then the standard library's `wave`
module, then ffprobe. File extensions are never consulted.

**Rationale.** The milestone forbids trusting extensions. Pillow and ffprobe
cover images and time-based media, but putting `wave` in between buys two real
things: uncompressed audio can be imported on a machine with no FFmpeg (so the
demonstration project can be *built* without it, and only *rendering* requires
it), and a WAV is described identically whether or not FFmpeg is installed,
which keeps test behaviour deterministic. `wave` parses the RIFF header, so this
is genuine content inspection, not an extension shortcut.

**Alternatives considered.**
- *ffprobe first for everything.* More uniform metadata, but makes every audio
  import depend on FFmpeg and makes results vary with the environment.
- *`python-magic` / libmagic.* Another dependency, and it identifies containers
  rather than decoding them — weaker evidence than a successful decode.

**Consequences.** Two code paths produce audio probes; both are covered by tests.
WAV metadata is slightly thinner than ffprobe's (no codec profile), which does
not matter for M0.1.

---

## D-006 — A rights basis is a provenance claim, never permission

**Date:** 2026-11-25 · **Status:** accepted (M0.1)

**Decision.** `RightsBasis` and `ReviewStatus` are separate fields. `unknown` can
never be `approved`. `user_supplied`, `proposed_fair_use` and `licensed` require
an attached `ApprovalRecord` before `approved`. Imports always produce
`unreviewed`, whatever basis is claimed — including for fixtures this project
generates itself.

**Rationale.** The most dangerous failure mode for this project is software that
appears to have cleared rights it has not cleared. Collapsing provenance and
permission into one field is exactly how that happens. Enforcing the rules in
the Pydantic model means an invalid combination cannot be constructed, let alone
persisted.

**Alternatives considered.**
- *A single `rights_status` field.* Simpler, and silently conflates "I made
  this" with "this may be published".
- *Auto-approving `original_work`.* Tempting for our own fixtures, and it would
  train the system to self-approve. Rejected: the demonstration therefore
  renders with four unresolved-rights warnings, which is the honest state.

**Consequences.** The demonstration project always emits rights warnings — by
design, and the CLI explains why. Approving anything requires a human action
that M0.1 provides no command for; records must currently be edited by hand.
That gap is documented rather than papered over with an auto-approve path.

---

## D-007 — Structural validity, render readiness and publication readiness are three fields

**Date:** 2026-11-25 · **Status:** accepted (M0.1)

**Decision.** `validate_project` answers structural validity; `assess_render_readiness`
answers renderability; publication readiness is reported as `null` with a note
saying M0.1 does not evaluate it.

**Rationale.** The milestone requires not equating a renderable project with a
publishable one. The only way to guarantee that is to make them different
fields, so no caller can accidentally read one as the other. Unresolved rights
are a *caution* for rendering and a *blocker* for publication — a single
"is it ready" boolean cannot express that.

**Alternatives considered.** A single readiness score or a severity threshold.
Rejected: it invites exactly the conflation being guarded against.

**Consequences.** Three states to explain in output and in docs. Callers must
choose which question they are asking, which is the point.

---

## D-008 — FFmpeg invoked only through explicit argument vectors

**Date:** 2026-11-25 · **Status:** accepted (M0.1)

**Decision.** Every external tool call goes through `run_tool(binary, list[str])`.
`shell=True` appears nowhere; no command line is built by string interpolation.

**Rationale.** Filenames are untrusted input. A project title, an imported
filename or an operator-supplied destination name could contain shell
metacharacters. An argument vector makes that impossible to exploit, and the
guarantee is structural rather than dependent on escaping being correct
everywhere.

**Alternatives considered.** `shlex.quote` on a shell string. Rejected: it works
until someone forgets, and there is no reason to accept that risk.

**Consequences.** Filter graphs are built as strings (they must be), so they are
assembled only from validated numeric values and palette colours — never from
paths. A test asserts that a filename full of metacharacters passes through
uninterpreted.

---

## D-009 — Font substitution is reported, never silent

**Date:** 2026-11-25 · **Status:** accepted (M0.1)

**Decision.** `resolve_font` returns a `FontResolution` recording whether the
requested family was found. When it was not, the description says "NOT the brand
font", `polymation fonts` reports it, and `demo create` prints a warning.

**Rationale.** The milestone forbids silently substituting fonts while claiming
brand fidelity. The proposed families (Space Grotesk, IBM Plex Serif, Silkscreen)
are not installed on the development machine, so substitution is the normal case,
not an edge case — which makes loud reporting essential rather than decorative.

**Alternatives considered.**
- *Vendoring the fonts.* Would give real brand typography. Rejected for M0.1:
  adding font binaries is a licensing decision for the owner, and the milestone
  forbids adding third-party assets.
- *Failing when a brand font is missing.* Rejected: it would block the
  demonstration on a dependency the milestone does not require.

**Consequences.** The demonstration renders with Pillow's built-in face and says
so. Fixture text is ASCII-only, because the fallback face has no em-dash glyph
and a missing glyph renders as a tofu box.

---

## D-010 — PyYAML added for channel configuration

**Date:** 2026-11-25 · **Status:** accepted (M0.1)

**Decision.** PyYAML is a runtime dependency, used only to load
`channels/<id>/*.yaml` via `yaml.safe_load`.

**Rationale.** The milestone's repository structure mandates `brand.yaml` and
`editorial.yaml`, and YAML is not in the standard library. PyYAML is the
de-facto standard, free, and has no transitive dependencies. `safe_load` never
constructs arbitrary Python objects.

**Alternatives considered.** Converting channel config to JSON and dropping the
dependency. Rejected: the required structure specifies YAML, and YAML's comments
genuinely matter for a hand-edited file that has to say "these values are
provisional".

**Consequences.** One dependency beyond the approved list, recorded here. Loaded
YAML is validated through Pydantic models, so a malformed file produces a clear
error rather than a confusing `KeyError` later.

---

## D-011 — `requires-python = ">=3.11"` while pinning 3.12

**Date:** 2026-11-25 · **Status:** accepted (M0.1)

**Decision.** `.python-version` pins 3.12, which CI installs and uses. The
package declares `requires-python = ">=3.11"`.

**Rationale.** 3.12 is the target. The development machine has 3.11.4, 3.14 and
3.15 available but not 3.12, and installing a new interpreter there was blocked
(see `docs/DEVELOPMENT_STATUS.md`). Setting the floor at 3.11 lets local
development proceed on the available interpreter while CI verifies the pinned
version. 3.11 is the correct floor because the code uses `datetime.UTC`, which
3.11 introduced.

**Alternatives considered.**
- *Hard-require 3.12.* Honest to the spec, and blocks all local work on
  something orthogonal to the milestone's goals.
- *Target 3.11 outright.* Rejected: the milestone asks for 3.12 where practical,
  and it is practical in CI.

**Consequences.** Local and CI runs use different interpreters, so local results
are not evidence about 3.12. `polymation doctor` reports this explicitly when
the running interpreter is not the pinned one. The two results are reported
separately in the implementation report.

---

## D-012 — `no_args_is_help=False` on the root CLI app

**Date:** 2026-11-25 · **Status:** accepted (M0.1)

**Decision.** The root Typer app sets `no_args_is_help=False` and the root
callback prints help and exits 0 when no subcommand is given.

**Rationale.** Click 8.2 changed `no_args_is_help` to raise a usage error, so
bare `polymation` exited 2 — reporting a usage error for what is really a
successful help request, and varying by Click version. Handling it in the
callback makes the behaviour explicit and stable across the supported range.
`invoke_without_command=True` is required anyway so that `--version` works
without naming a subcommand.

**Alternatives considered.** Pinning Click. Rejected: pinning a transitive
dependency to work around a behaviour we can simply own.

**Consequences.** Sub-groups (`asset`, `rights`, `demo`) still use
`no_args_is_help=True` and exit 2 when invoked without a subcommand, which is
correct — naming a group without a command *is* a usage error.

---

## D-013 — `UnsafePathError` also inherits from `ValueError`

**Date:** 2026-11-25 · **Status:** accepted (M0.1)

**Decision.** `UnsafePathError(PolymationError, ValueError)`.

**Rationale.** Path validation is called from two places: directly by the
importer, and from inside Pydantic field validators that screen stored paths.
Pydantic only converts `ValueError` and `AssertionError` into `ValidationError`.
Without the `ValueError` base, a traversing path in a hand-edited manifest would
escape the model-validation boundary instead of being reported alongside other
field problems.

**Alternatives considered.** Catching and re-raising as `ValueError` in each
validator. Rejected: repetitive, and easy to forget in a new validator.

**Consequences.** A traversing path found while *loading* a document surfaces as
`DocumentDecodeError` (exit 3, a validation failure), whereas one supplied
*directly* by the operator surfaces as `UnsafePathError` (exit 7, unsafe input).
Both are correct for their context, and both are tested.

---

## D-014 — Pinned-Python validation runs in a container; containers are not a runtime requirement

**Date:** 2026-11-25 · **Status:** accepted (M0.2 baseline closure)

**Decision.** `scripts/verify-python312.sh` + `docker/verify.Dockerfile` run the
full verification suite — lockfile install, lint, format, all tests including
real-FFmpeg integration, and the rendering demonstration — under the
interpreter pinned in `.python-version`, inside a disposable container. The
host repository is mounted **read-only** and copied inside, so neither the host
working tree nor the host `.venv` is touched.

**Rationale.** M0.1 closed with a genuine gap: all local evidence came from
Python 3.11.4 rather than the pinned 3.12, because this host is Amazon Linux 2
with glibc 2.26 while published Pillow wheels target `manylinux_2_28` (D-011).
The independent review classified A03 as PARTIAL for that reason. Docker was
already installed with a reachable daemon, so an isolated environment was
available without any privileged host modification — no `sudo`, no system
package installation, no change to the host interpreter set.

The container also verifies something the host cannot: that the pin is
*correct*. The entrypoint compares the running interpreter against
`.python-version` and fails if they differ, so the check cannot silently
degrade into "some Python passed".

**Alternatives considered.**
- *Build Python 3.12 from source into a user prefix.* Workable, but it adds a
  bespoke interpreter to the host that nobody else can reproduce, and it would
  still need libjpeg/zlib headers to build Pillow from source.
- *`brew install python@3.12`.* The formula is not present in this Homebrew
  installation, and relying on Homebrew's own glibc makes the result specific
  to Homebrew hosts rather than to the pin.
- *Installing image codec headers so Pillow builds from source under 3.12.*
  Possible, but it validates a locally compiled Pillow rather than the wheel
  that `uv.lock` actually pins — weaker evidence, not stronger.
- *Lowering the pin to 3.11.* Rejected: the milestone forbids silently changing
  the Python requirement, and the pin is the deliberate target.

**Consequences.** Verification now has two tiers, and they are reported
separately: host (`scripts/verify.sh`, Python 3.11, FFmpeg 9.1) and pinned
(`scripts/verify-python312.sh`, Python 3.12, FFmpeg 7.1.5). Running the
pinned tier needs Docker, which is a *development* dependency only — the
application itself runs directly on any host with Python 3.11+ and FFmpeg, and
no container is involved in running or deploying it.

The two tiers use different FFmpeg builds, so encoded bytes differ between them
(356 122 vs 356 559 bytes for the same demonstration). That is expected: the
output *specification* is what is asserted, not a byte-for-byte hash across
encoder versions. Output remains byte-reproducible for a fixed FFmpeg build.

---

## D-015 — `timeline.json` is a new optional document, not a manifest migration

**Date:** 2026-11-25 · **Status:** accepted (M0.2)

**Decision.** The composition timeline is its own document with its own schema
version. `ManifestPaths` gained defaulted `timeline` and `cache_dir` fields.
The manifest's own `schema_version` stays `1.0`.

**Rationale.** Every field of `ManifestPaths` already had a default, which is
what makes adding one backward compatible: an M0.1 manifest that predates
`timeline` validates cleanly and picks up the default. A separate document was
right rather than extending the storyboard because the two change for different
reasons — the storyboard records creative intent, the timeline records
executable placement — and because a project with no timeline is still valid.

**Alternatives considered.**
- *Extend the storyboard with executable fields.* Rejected: it would force
  every editorial change through a schema that also carries encoder-facing
  detail, and conflate two meanings the milestone explicitly separates.
- *Bump the manifest schema version and write a migration.* Rejected as
  unnecessary: a defaulted additive field needs no migration, and a migration
  with nothing to migrate is dead code.

**Consequences.** M0.1 projects load unchanged, verified by a test that strips
the new keys from a manifest and reloads it. The reverse is not true: a manifest
written by M0.2 has keys M0.1's `extra="forbid"` would reject. That is accepted
— M0.1 is superseded — but it means downgrading is not supported.
`bundle.timeline` is `Optional`, so every consumer must handle `None`.

---

## D-016 — Text becomes pixels before FFmpeg sees it

**Date:** 2026-11-25 · **Status:** accepted (M0.2)

**Decision.** All overlay and caption text is wrapped, measured and drawn to an
RGBA PNG by Pillow. FFmpeg receives only the file's path, as one element of an
argument vector. `drawtext` is not used anywhere.

**Rationale.** The milestone requires that arbitrary approved text be handled
safely and not interpolated into filter expressions. `drawtext` needs escaping
for `:` `'` `\` `%` and more, and the rules differ between the filter-graph
parser and the filter's own argument parser. Getting that wrong on
operator-supplied text is a command-injection-shaped bug. Rendering to pixels
removes the class of bug rather than defending against it: there is no escaping
to get wrong, because there is no text in the filter string.

It also buys real capability — wrapping, mid-word breaking, per-line alignment,
a padded background box, and a line budget with an ellipsis — all of which
`drawtext` does poorly or not at all.

**Alternatives considered.**
- *`drawtext` with careful escaping.* Rejected on the reasoning above. It also
  cannot wrap text at all, which the milestone requires.
- *ASS/SSA subtitles for captions.* Capable, but it is another text format with
  its own escaping rules, and it would split caption rendering from overlay
  rendering for no benefit.

**Consequences.** One PNG per overlay per render, written to a scratch
directory — cheap, and the files are small because the box shrinks to its
content. Glyph coverage becomes a font problem rather than a filter problem:
the fallback chain covers Latin-1, Greek and Cyrillic, but **no installed font
covers CJK on this host**, so Japanese text renders as tofu. That is a real
limitation for a channel about Japanese media and is recorded in
`DEVELOPMENT_STATUS.md`.

---

## D-017 — Ducking is gain automation, not a sidechain compressor

**Date:** 2026-11-25 · **Status:** accepted (M0.2)

**Decision.** Music attenuation under narration is computed from the narration
segments' known integer sample spans and applied as a piecewise `volume`
envelope with linear attack and release ramps. `sidechaincompress` is not used.

**Rationale.** The narration positions are *already known exactly* — they are
timeline data, not something to be discovered from a signal. A compressor keyed
off the narration waveform makes the result depend on the narration's level and
dynamics, which means the same timeline ducks differently when the narration is
re-recorded slightly louder, and a test cannot assert where music should be
quiet without reasoning about the detector. Automation is reproducible and
directly verifiable.

Touching windows are merged before the envelope is built, so overlapping lead
times cannot double-attenuate.

**Alternatives considered.**
- *`sidechaincompress`.* More "natural" sounding and the conventional broadcast
  approach. Rejected for this milestone on reproducibility and testability; it
  is a reasonable M0.3+ option once there is real narration to tune against.
- *A fixed music level with no ducking.* Rejected: the milestone explicitly
  says not to assume a fixed background level is universally appropriate.

**Consequences.** The envelope is a long `volume` expression when there are many
narration segments — numeric only, so no escaping concern, but it does grow.
Ducking shape is linear rather than following a compressor's curve, which is
less sophisticated than a real mix engineer would want. The attenuation,
attack, release and lead times are all configurable.

---

## D-018 — Cross-scene crossfades are not supported

**Date:** 2026-11-25 · **Status:** accepted (M0.2)

**Decision.** `cut`, `fade_from_black` and `fade_to_black` apply within a shot;
`crossfade` applies only between shots **inside one scene**. A crossfade on a
scene's `transition_in`/`transition_out` is rejected by both the schema and the
validator.

**Rationale.** A scene is the unit of caching, and caching is only sound if a
scene renders independently. A cross-scene crossfade makes scene *N*'s output
depend on scene *N−1*'s, so editing one scene would invalidate its neighbour,
and the two could no longer be rendered or reused separately. The milestone
explicitly permits deferring this if it complicates independent scene
rendering — it does, fundamentally.

Fades to and from black happen *inside* the owning span, so they never change
the timeline duration. Within-scene crossfades do consume timeline, and the
overlap is accounted for explicitly in the shot spans rather than left implicit.

**Alternatives considered.**
- *Render overlapping scene pairs as a combined unit.* Would work, at the cost
  of a cache whose unit is sometimes a scene and sometimes a pair — much more
  complexity for a transition that is rarely the right editorial choice between
  two scenes anyway.
- *Cross-fade at assembly by re-encoding the join.* Defeats the stream-copy
  concatenation that makes warm renders fast.

**Consequences.** A documented limitation: scene-to-scene transitions are a cut
or a fade through black. Recorded in `DEVELOPMENT_STATUS.md` and
`COMPOSITION.md`.

---

## D-019 — Final assembly has its own cache

**Date:** 2026-11-25 · **Status:** accepted (M0.2)

**Decision.** A second cache under `.cache/assembly/<profile>/`, keyed on the
scene digests plus the audio mix, the loudness target and the caption text.

**Rationale.** Found by measurement, not by design. Scene caching made the
scene-rendering phase nearly free on a warm run, but a warm 180-second final
render still took 115 s — 112 s of it in assembly. The cause: burning in
captions changes pixels, so the concatenated video must be re-encoded, which
defeats the stream-copy path that assembly otherwise uses.

Assembly genuinely has dependencies that belong to no single scene — the audio
mix, the loudness target, the caption text — which is exactly the case the
milestone anticipates in allowing separate cache dependencies for global mixing
and final assembly. With the cache, warm assembly is 0.1 s and a warm render is
~1.2 s.

**Alternatives considered.**
- *Cache only the captioned video, re-mux audio each time.* Cheaper to store,
  but the audio path includes a two-pass loudness measurement that decodes the
  whole programme twice — tens of seconds, for no benefit when nothing changed.
- *Accept slow warm renders when captions are burned in.* Rejected: selective
  rendering is a headline goal of the milestone, and "fast unless you use
  captions" is not selective rendering.

**Consequences.** Cached output is stored once more on disk (about 20 MB for the
reference fixture at final quality), and a hit is a file copy to the
destination. Both caches are reported separately by `cache status`. Superseded
entries are not garbage-collected.

---

## D-020 — The brand fonts are vendored in-repo under the SIL OFL

**Date:** 2026-12-04 · **Status:** accepted (M0.3) · **Amends:** CLAUDE.md §6

**Decision.** Space Grotesk, IBM Plex Serif and Silkscreen are committed to the
repository under `src/polymation/branding/fonts/`, each family alongside its own
`OFL.txt`. CLAUDE.md §6, which previously forbade adding *any* font to the
repository, is amended to permit fonts under a license that explicitly allows
redistribution, and to keep forbidding everything else.

**Rationale.** M0.1 and M0.2 both shipped with the same permanent caveat: every
rendered glyph was a DejaVu substitute, and the tooling had to say "NOT the
brand font" on every render. That is the gap M0.3 exists to close, and it cannot
be closed by a font that is not present.

All three families are licensed SIL OFL 1.1, which permits redistribution
including in bundled form. They are also small — 577 KB for all three, against
9.4 MB for a single CJK face — so vendoring costs almost nothing.

Vendoring rather than installing matters more than it first appears, because
**font file checksums are part of the scene cache key** (D-020 interacts with
the M0.2 cache design). A host-install strategy means two machines with the
same family name but different font files produce different pixels and
different cache keys, and CI would need an install step whose version could
drift from the developer's. In-package vendoring makes the font a dependency
that travels with the code, so a render is reproducible by construction.

They live *inside* the package rather than at the repository root so an
installed wheel carries them. A root-level `assets/` directory would be lost by
`pip install`, which would silently reintroduce the substitution the milestone
set out to remove — the worst possible failure mode, because it degrades quietly.

**Alternatives considered.**
- *Install on the host via a documented script.* Keeps §6 untouched, but makes
  renders depend on whether someone ran the script, and splits the font version
  between developer and CI. Rejected on reproducibility.
- *Rebrand onto pre-installed families (DejaVu, Liberation).* Zero install, zero
  licensing question — but the brand becomes "whatever ships with Linux" rather
  than a design choice, which is the opposite of what a branding milestone is
  for.
- *Keep the typography parameterised and defer the font entirely.* Lowest
  commitment, and leaves the templates unjudgeable: a card cannot be reviewed
  for brand fidelity when it is not rendered in the brand.

**Consequences.** `uses_only_brand_fonts()` now returns true for this channel,
so a render may honestly claim brand typography — the first time that has been
possible. `audit_vendored_fonts()` is checked by a test, so a family added
without its license is a test failure rather than a licensing defect found later.

Two limits remain. **CJK is still uncovered**: Noto Sans JP is OFL too, but at
9.4 MB per face it is an install step rather than a vendored one, so Japanese
text still renders as tofu. And the OFL's reserved-font-name clause means these
files must not be modified and redistributed under the same names, which is not
a constraint this project has reason to hit but is worth recording.

The palette and wordmark remain provisional; only the typography dependency is
resolved.

---

## D-021 — Typography is specified in frame-relative units

**Date:** 2026-12-04 · **Status:** accepted (M0.3)

**Decision.** The type scale defines each role's size as a *fraction of frame
height*, and the renderer scales every pixel quantity in a `TextStyle` —
`font_size_px`, `padding_px`, `line_spacing_px` — by the ratio between the
render profile and the timeline's authoring resolution.

**Rationale.** This was a latent M0.2 bug, found by measuring rather than by
reading. M0.2 scaled overlay *offsets* between profiles but not font sizes, so
a timeline authored at 1920x1080 and rendered at 960x540 produced text occupying
**44.8% of frame height where it should have occupied 13.1%** — over three times
its intended size, wrapping differently as a result.

It went unnoticed because conformance checking covers resolution, frame rate and
codecs, not typography, and because the M0.2 report only ever examined final
frames. The claim in M0.2's documentation that offsets scale "which is what
makes preview a faithful stand-in for final" was too broad: offsets scaled, type
did not. Preview was not faithful.

A relative scale also makes the type system expressible as design intent — "a
caption is 3.15% of frame height" — rather than as a pixel number that is only
correct at one resolution.

**Alternatives considered.**
- *Keep absolute pixels and require a timeline per profile.* Doubles the
  authoring work and guarantees the two drift apart.
- *Scale only `font_size_px`.* Leaves padding and line spacing absolute, so a
  text box's proportions change with resolution even when the glyphs do not.

**Consequences.** `TextStyle` still carries pixel values, because that is what
the renderer needs and what a hand-edited timeline can express; templates
compute them from the scale against the timeline's authoring height. A template
must therefore be given the *authoring* height, not the render profile's —
passing the profile's would double-scale, which is why the parameter is named
`authoring_height` and documented.

Regression coverage asserts a text block occupies the same fraction of the frame
in both profiles.

## D-022 — Media-bearing templates are a thin layer over the renderer's fit modes

**Date:** 2026-12-04 · **Status:** accepted · **Milestone:** M0.3.1

The archival showcase (T02) and annotated evidence (T05) present source media
rather than sitting on a flat card. Three ways to build that were considered.

**Rejected: let the template transform the media.** Scaling, cropping or
pillarboxing inside the template duplicates the renderer's fit modes, which are
already non-distorting and already tested against decoded pixels. Two
implementations of the same geometry drift, and the drift shows up as
annotations pointing at the wrong thing.

**Rejected: draw the bars as overlay panels.** Tried, built, rendered, removed.
An overlay anchors *inside the safe area*, so a bar-width panel at
`MIDDLE_LEFT` lands on the image instead of in the bar. It looked plausible in
the overlay list and was wrong on sight. Branded pillarboxing is the **scene
background** under a `CONTAIN` fit; the template reports the colour it wants via
`TemplateResult.pillarbox_color` and changes nothing itself.

**Accepted:** a media-bearing template emits text overlays and a fit
*recommendation*. `archival_fit()` returns the mode and the leftover bar width;
the caller sets the shot. Annotations are declared in source-relative
coordinates and mapped by `map_source_rect`, which derives its geometry from the
same ratio the renderer uses — so an annotation declared once is correct at
960×540 and 1920×1080, contained or covered, with no per-profile authoring.

**Consequence:** templates cannot become a second rendering path, which is the
property that keeps scene caching meaningful. The cost is that a media-bearing
template is useless without a caller that honours its recommendation; the
showcase demonstrates one, and `ShowcaseCard` carries the media so a card is
reviewable as rendered rather than as a list of overlays.

## D-023 — Japanese is a declared companion face, never a silent fallback

**Date:** 2026-12-04 · **Status:** accepted · **Milestone:** M0.3.1
**Amends:** D-020 (extends the OFL exception to the Noto CJK families)

M0.3 shipped with no Japanese coverage, so Japanese text rendered as
replacement boxes. For a channel about Japanese media that is a defect, not a
limitation, and the owner directed that the ~9.4 MB footprint was not a reason
to defer it.

**Rejected: a system-wide fontconfig fallback.** It makes a render depend on
which machine produced it, which is exactly what D-020 vendored fonts to avoid,
and it would silently pick whatever CJK face happens to be installed.

**Rejected: setting whole lines in Noto.** Noto Sans JP has Latin glyphs, so
`1995年 — Super Famicom` would render entirely in Noto — replacing brand
typography with Noto's Latin design wherever a single kanji appears.

**Accepted:** three pieces.

1. **Vendored, licensed, provenanced.** Noto Sans JP (regular, medium, bold) and
   Noto Serif JP (regular) under SIL OFL 1.1, each with its `OFL.txt`, recorded
   in `fonts/PROVENANCE.json` with the source archive's URL and checksum.
   19.6 MiB of fonts in total. The serif is vendored because the quote card's
   defining feature is that quoted material is set in a serif; a Japanese
   quotation falling back to the sans would stop reading as a quotation.
2. **Declared pairing, in configuration.** `japanese_family` per family role in
   `channels/<id>/brand.yaml`, because which Japanese face sits beside which
   Latin one is a judgement about register. The accent role maps to the sans
   deliberately and visibly: Silkscreen is a pixel face with no kana, and a
   *declared* cross-register mapping is honest where a silent one is not.
3. **Per-run rendering, and refusal.** Text is split into script runs and each
   run drawn with its declared face, sharing a baseline. Digits are classified
   Latin so `1995年` keeps the brand's figures. Coverage is read from the font's
   own `cmap` — rendering cannot answer the question, because FreeType draws
   `.notdef` as an ordinary bitmap — and text that no declared face can draw is
   **refused** at both timeline validation and render time rather than shipped
   as boxes.

**Consequence:** a render may now claim Japanese typography as a checked fact.
The repository carries 19.6 MiB of fonts, and both faces of every text overlay
are in the scene cache key, so changing a Japanese face correctly invalidates
every scene that set Japanese. CJK beyond Japanese (Korean, Chinese) is still
uncovered and undeclared, which is the honest scope of a channel about Japanese
media.

## D-024 — The palette has semantic roles, not only measured contrast

**Date:** 2026-12-04 · **Status:** accepted · **Milestone:** M0.3.1

M0.3 chose every colour by measurement: for a given background, take whichever
palette entry contrasts best. Correct, and insufficient. It put labels on a
vermilion panel at 4.46:1 — legible, under the comfort target, and wrong,
because vermilion is the channel's accent and an accent carrying body text stops
reading as an accent.

**Accepted:** `branding/surfaces.py` assigns roles. Three text-bearing surfaces
(indigo, parchment, amber) with primary text, secondary text and accent defined
per surface; vermilion is `DECORATIVE_ONLY` — rules, ticks, markers, annotation
highlights, dividers. Role and measurement are separate gates and **both** must
pass; the stricter one wins.

**Consequence:** all three surfaces now clear 4.5:1 rather than merely 3.0:1,
and the two contrast warnings every comparison card used to carry are gone — not
by lowering a threshold but by no longer making the accent a surface. The base
palette values are untouched and remain provisional (M-16): this constrains how
the existing colours combine, and changes none of them.

## D-025 — The palette is a named mapping with semantic roles, not fixed fields

**Date:** 2026-12-04 · **Status:** accepted · **Milestone:** M0.3.2
**Supersedes:** the provisional palette M0.1 proposed (kept at
`channels/polymation-classic/`) · **Extends:** D-024

The project owner rejected the previous artistic direction — the colours were
dull, the presentation uninteresting, and it read as an academic documentary
rather than entertainment for gamers and anime fans — and approved a new
palette and tagline.

Implementing that revealed the real problem. `ColorPalette` declared
`crt_amber`, `deep_indigo`, `parchment_cream` and `vermilion` as **model
fields**, so one channel's palette was baked into the schema: a second brand was
inexpressible, replacing the first meant a schema change, and 134 references
across 29 files named colours directly. That directly contradicts
`COMMERCIAL_READINESS.md` R2, which requires a future customer to bring their
own colours without inheriting Polymation's.

**Accepted:** two changes, together.

1. **The palette is a mapping.** `ColorPalette.colors` is `dict[str, str]`;
   names belong to the channel and mean nothing to the code.
2. **Templates ask for roles.** `brand.color_roles` maps seven roles
   (`surface_primary`, `surface_alt`, `text_primary`, `text_secondary`, and
   three accents) to colour names, validated at load. No module under `src/`
   names a brand colour any more.

Everything else is **derived by measurement**: which colours may carry text,
which are decoration, which accents work on which surface. D-024 wrote that
classification by hand; it is now computed, and on the old palette the
computation reproduces the hand-written answer exactly — vermilion decorative,
the other three text-bearing — which is the evidence that deriving it was safe.

**Consequence.** A rebrand is a YAML change. The approved palette turns out to
have **no decorative-only colour at all**: every entry can carry comfortable
text in some pairing, where the old palette had one that could not carry text
against anything (vermilion, best case 3.79:1). The deprecated channel still
loads and renders, so pre-M0.3.2 renders remain reproducible. Schema defaults
that referenced a palette entry became literals, because a brand-agnostic
schema cannot have a default naming one channel's colour.

## D-026 — Imagery-first composition: gradient scrims and veils

**Date:** 2026-12-04 · **Status:** accepted · **Milestone:** M0.3.2

The owner's feedback was that the slides lacked imagery and the presentation was
uninteresting. The templates could not have fixed that: every one assumed text
was the primary element, and the only tool for putting text over media was a
flat opaque panel — a box around the caption, which is precisely the corporate
slide aesthetic being rejected.

**Accepted:** two primitives, with different guarantees.

A **scrim** is a full-frame colour panel with an eased alpha ramp
(`GradientDirection`, `text.GRADIENT_EASE`). It protects text anchored low while
leaving the top of the subject untouched. Full-frame and centre-anchored, not
sized to its fade: an overlay anchors inside the *safe area*, so a
bottom-anchored scrim stops short of the frame edge and leaves a bright
unprotected band — the same mistake as D-022's pillarbox panels, and found the
same way, by rendering a card over imagery and looking at it.

A **veil** is a flat full-frame dim, for templates whose text is centred. A
bottom-up gradient protects the bottom of the frame, and centred text is not
there — which is exactly what the quote, chapter and closing cards did on their
first render over imagery.

**The veil carries a guarantee the scrim does not.**
`guaranteed_contrast_over_veil` computes contrast against the *brightest image
possible*, so a veil of known colour and opacity has a floor every darker image
beats. At 0.68 over this brand's surface, white text is guaranteed **6.4:1
against any imagery whatsoever**. This is the first time anything in the project
could promise contrast over unknown media; gap M-20 shrinks from "unverifiable"
to "unverifiable unless veiled".

**Consequence.** Templates accept imagery and compose over it. Anchoring text
low with a gradient is still the better composition where content allows,
because it leaves more of the image visible — the guarantee is the reason to
veil, not a reason to prefer veiling.
