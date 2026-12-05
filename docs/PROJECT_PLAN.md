# Project plan

**Authorized through M0.3.** M0.1 and M0.2 are complete and reviewed; M0.3 is
complete and awaiting review. Every milestone from M0.4 onward is *planned* and
subject to revision: scope, ordering and technology choices may all change once
the preceding milestone is reviewed. Nothing from M0.4 down should be treated as
a commitment, and no agent may begin a later milestone without explicit
authorization from the project owner.

Status at a glance:

| Milestone | State |
|---|---|
| M0.1 — Foundation and Pilot Workspace | **complete** |
| M0.2 — Core Video Composition and Rendering | **complete** |
| M0.3 — Branding and Visual Templates | **complete** (incl. M0.3.1 and M0.3.2), awaiting creative review |
| M0.4 — Pilot Production and Creative Validation | planned |
| M1–M8 | planned, subject to revision |

---

## M0.1 — Foundation and Pilot Workspace — **complete**

Establish a clean, reproducible software foundation with a narrow vertical
slice through to rendering.

Delivers: repository and tooling; versioned Pydantic data contracts; project
initialization and manifest storage; media import with checksums, provenance and
rights records; project validation separating errors from warnings and
structural validity from render readiness; a 15-second original synthetic
rendering demonstration verified by ffprobe; CLI, tests, CI and documentation.

Explicitly not delivered: any content generation, any publishing, the real
rendering engine. See `docs/DEVELOPMENT_STATUS.md`.

---

## M0.2 — Core Video Composition and Rendering — **complete**

Turn the proof of concept into a usable renderer.

Delivered: a frame-exact composition timeline separate from the storyboard;
video-source shots alongside stills with trimming and frame-rate normalisation;
three non-distorting fit modes plus explicit crop; deterministic pan and zoom;
seven timed overlay primitives with safe-area placement and safe arbitrary text;
four independent audio buses with automation ducking and two-pass loudness
normalisation; SRT import, export and burn-in; cuts and fades to and from black,
plus within-scene crossfades; preview and final profiles; content-addressed
per-scene and per-assembly caching; advisory locking and journalled writes; an
original 180-second engineering reference fixture with measurable A/V sync.

The open questions resolved as: **render scenes separately and concatenate by
stream copy** (which is what makes selective rendering possible), and keep the
timeline a sequence of scenes each holding a sequence of shots, with crossfade
overlap accounted for explicitly in the spans.

Deferred with documentation: cross-scene crossfades (they would break
cache isolation), retiming, and motion on video sources. See
`docs/DEVELOPMENT_STATUS.md` §4.

---

## M0.3 — Branding and Visual Templates — **complete**

Production-quality visual language driven by configuration.

Delivered, after the M0.3.1 corrective assignment: eight templates (editorial
opening, archival showcase, comparison, historical timeline, annotated evidence,
quotation, chapter marker, closing) plus the reusable lower third and caption
style; a typography system with the font dependency resolved by vendoring five
OFL families in-package, Japanese included (D-020, D-023); semantic colour roles
over the unchanged provisional palette (D-024); computed safe-area, legibility
and collision rules; and a 76-second visual showcase film rendered at both
profiles. Evidence:
[`ACCEPTANCE_CRITERIA_M03.md`](ACCEPTANCE_CRITERIA_M03.md) — 32 PASS, 1 PARTIAL,
1 NOT EXECUTED.

Authorized 2026-12-04. M0.3.1 corrective assignment completed 2026-12-04.
M0.3.2 — the owner's approved brand redesign — completed 2026-12-05: new palette
and tagline, semantic colour roles replacing hardcoded colour names,
imagery-first templates with scrim and veil primitives, and an
entertainment-first editorial standard (D-025, D-026). Status and the D01-D15
matrix: [`ACCEPTANCE_CRITERIA_M032.md`](ACCEPTANCE_CRITERIA_M032.md).

**Not closed.** Human creative review is outstanding by design — C34 in the
M0.3 matrix, D15 in M0.3.2's. The packages at `review/m03/` and `review/m032/`
exist so the owner can execute it.

**D14 is also outstanding and blocked**, not deferred: a 30-second creative
specimen needs approved imagery that has not been supplied, and generated
fixtures are not a substitute. The palette and tagline are now approved; the
wordmark is still set type standing in for artwork. The owner decisions this milestone turns on — the final
palette, wordmark and typefaces — are recorded as they are made; values in
`channels/polymation/` remain provisional until then, and the tooling continues
to say so rather than implying brand fidelity.

---

## M0.4 — Pilot Production and Creative Validation — *planned*

Produce one complete video end to end, by hand where necessary, to find out
whether the pipeline produces something worth watching.

Anticipated: a full human-written script and storyboard; genuinely cleared or
original visuals; a real narration recording; a finished render reviewed against
`docs/EDITORIAL_STANDARD.md`; a written retrospective on what the tooling got
wrong.

This is the milestone that validates the premise. Later milestones should not
start before it.

---

## M1 — Research and Topic Discovery — *planned*

Anticipated: topic backlog with editorial scoring; structured source capture
with citations; claim extraction into `FactualClaim` records; per-claim
verification status; a research brief that feeds the script stage.

Constraint that must survive into implementation: a claim without a source is
not usable, and verification is a human judgement.

---

## M2 — Script and Storyboard Generation — *planned*

Anticipated: assisted drafting of narration against the editorial standard;
shot-list proposal from narration; pronunciation note capture; revision history;
an explicit human approval gate before anything proceeds.

Requires an LLM dependency and therefore a cost decision the owner must make
first. AI-drafted narration must remain `draft` until a human approves it.

---

## M3 — Automated Narration and Asset Production — *planned*

Anticipated: text-to-speech narration with pronunciation overrides; original
graphic generation from templates; a rights-aware asset acquisition workflow.

Hard constraints to carry forward: every generated asset is marked
`ai_generated`; no acquisition path may auto-approve rights; no automated
copyright determination, ever.

---

## M4 — Integrated Production Pipeline — *planned*

Anticipated: one command driving research → script → storyboard → assets →
render, with checkpointing, resumability and approval gates that actually block.

---

## M5 — Packaging and Quality Assurance — *planned*

Anticipated: captions and transcripts; thumbnail generation; title and
description drafting; loudness normalisation; automated QA (legibility, audio
levels, duration conformance, rights completeness) as a release gate.

---

## M6 — Channel Launch and Audience Validation — *planned*

Anticipated: channel setup; a small batch of videos published **manually** by
the owner; audience and retention measurement; an editorial retrospective.

Deliberately manual. Publishing automation does not precede evidence that the
videos are worth publishing.

---

## M7 — Publishing and Analytics Automation — *planned*

Anticipated: YouTube API integration behind an explicit approval gate; scheduled
release; analytics ingestion; performance reporting against editorial decisions.

Requires: owner authorization, credential handling design, and a review of the
security posture that M0.1 deliberately avoided needing.

---

## M8 — Commercial Evaluation and Scaling — *planned*

Anticipated: cost-per-video accounting; throughput analysis; a decision on
whether multi-channel orchestration is justified; an honest assessment of
whether the engine should continue.

---

## Sequencing principles

1. **Creative validation gates automation.** M0.4 decides whether M1–M5 are
   worth building.
2. **No capability ships without its guard rails.** Rights tracking preceded
   asset import; approval invalidation preceded approval workflows.
3. **Paid dependencies require an explicit decision.** M2, M3 and M7 each need
   one. Expected cost through M0.4 is $0.
4. **A later milestone never pre-empts an earlier one.** No speculative
   scaffolding.
