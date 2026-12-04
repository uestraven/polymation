# Commercial readiness — architectural review

Status: review only, as of 2026-12-04 (M0.3.1).

Polymation Studio **may** eventually become a paid online service delivering
downloadable production assets. This document records what the current
architecture already satisfies, what conflicts with that direction, and what a
correction would involve.

**Nothing here is implemented or authorized.** No website, no cloud
infrastructure, no billing, no customer accounts, no cloud rendering. The
platform remains local-first and that is deliberate (D-004). This is a review so
that a future decision is informed, not a plan that is underway. Expected
external cost remains **$0.00**.

The six requirements below were supplied by the project owner. Each is assessed
against the code as it exists, with the evidence that supports the assessment.

---

## R1 — Production functionality must remain callable independently of the CLI

**Satisfied.** Verified rather than assumed.

No library module imports anything from `polymation.cli` or
`polymation.cli_render`, and `grep -c typer` returns zero for
`rendering/engine.py`, `timeline/compile.py` and `branding/templates.py`. Every
command follows the shape recorded in `ARCHITECTURE.md` §11: resolve inputs,
call a library function, format output. The composition engine, the template
layer, validation and the showcase builder are all plain Python functions
taking a `Workspace` and a `ChannelConfig`.

`scripts/review_package.py` is the existing proof: it drives the whole pipeline
by importing the library, using the CLI only where a subprocess boundary is
convenient for rendering.

**Caveat.** "Callable" is not "designed as an API". Several functions take a
`ProjectBundle`, which is a filesystem-backed object, so a service would be
calling a local-filesystem library. That is a boundary question, not a coupling
to the CLI.

## R2 — Brand configurations must support future customer-specific instances

**Satisfied in structure, single-tenant in practice.**

`channels/<channel_id>/{brand,editorial}.yaml` is already per-channel, and
`load_channel_config(workspace, channel_id)` is parameterised — the machinery
for many brands exists and is exercised by every command's `--channel` flag.
The type scale resolves family *roles* through configuration (D-023), so a
different customer's typefaces are a configuration change.

**What is single-tenant:** `channels/` lives in one workspace root, and
`DEFAULT_CHANNEL_ID = "polymation"` is a module constant. Neither blocks
multi-tenancy — `Workspace(root=...)` already parameterises the whole tree, so
one workspace per customer works today — but there is no tenant *identity*, no
isolation guarantee between channels in one workspace, and no per-tenant quota.

**Correction, if needed:** a tenant is a workspace. Keep it that way rather than
threading a tenant id through every call; the path-safety layer
(`validation/paths.py`) already refuses to read or write outside a project
directory, which is the property isolation would depend on.

## R3 — Generated artifacts must remain independently exportable

**Satisfied for media, unsatisfied for provenance.**

Rendered output is a plain file: `projects/<id>/output/<id>-<profile>.mp4`, plus
a sidecar `.srt`. Nothing is in a proprietary container, no database is
involved, and `review/m03/` demonstrates a full export assembled by copying
files. Scene intermediates and caches are separate from output, so an export
never has to carry them.

**The gap:** there is no `export` command and no export *manifest*. A customer
download would need to state what it contains, which rights basis each item
carries, and what it may be used for. Today that information exists in
`assets.json` and `rights.json` but nothing assembles it into a portable
statement that travels with the artefact.

**Correction:** an export manifest listing each file with its checksum, rights
basis, rights holder and permitted use — derived from the existing records,
inventing nothing. Small, and worth doing before any delivery exists.

## R4 — Future paid production operations must report attributable costs

**Not satisfied — nothing exists, correctly.**

No module references cost, price or billing. Every operation today is free: no
paid API, no metered service, no credential. There is no cost concept to
attribute.

**Correction:** when a metered operation is first introduced — a hosted TTS
call, say, or cloud rendering — it must report its own cost at the point of use,
attributed to a project and an operation. The place this attaches is the same
place every other per-operation fact attaches: the render outcome and the
project manifest. Introducing a cost ledger *before* there is a cost would be a
speculative abstraction, which `CLAUDE.md` §1 forbids, so this stays a recorded
requirement rather than a stub.

## R5 — Rights must distinguish commercial rendering from standalone redistribution

**Not satisfied. This is the substantive gap.**

`RightsRecord` carries a `RightsBasis` (`original_work`, `licensed`,
`public_domain`, `user_supplied`, `proposed_fair_use`, `unknown`), a rights
holder, and an `intended_editorial_use` string. The model is sound and refuses
to self-approve.

But a basis answers *where material came from*, not *what may be done with it*,
and these are two different permissions:

- **Commercial rendering** — the material may appear inside a video that is
  sold or monetised. Composited, transformed, one element among many.
- **Standalone redistribution** — the material may be delivered to a customer
  as a downloadable asset in its own right.

The second is strictly stronger and a licence can grant one without the other.
Stock licences routinely permit the first and forbid the second; so does OFL for
fonts, in the other direction. Nothing in the schema can express the difference,
so a future product could ship an asset it had no right to ship while every
rights check passed.

**Correction:** add explicit permission flags to `RightsRecord` —
`permits_commercial_render` and `permits_standalone_redistribution` — each
defaulting to **unset**, never inferred from the basis, and each requiring a
recorded human approval exactly as approval works now. An export path must
refuse any item whose standalone flag is not affirmatively set. This is a schema
change and belongs to whichever milestone first builds delivery, not to M0.3.

## R6 — Bundled software resources, including fonts, must not become customer-downloadable production assets

**Satisfied by construction, and now by a test.**

The vendored fonts live **inside the installed package**, at
`src/polymation/branding/fonts/`. They are never imported as project assets: no
font file appears in any `assets.json`, because `import_asset` is only ever
called on generated media. A project's asset collection is therefore incapable
of carrying a font, and an export built from that collection cannot leak one.

This is asserted by `test_no_font_is_ever_a_project_asset`, which builds the
showcase — the project with the most generated assets — and checks that no
asset's stored path or source names a font file.

**What OFL does and does not permit.** SIL OFL 1.1 permits bundling the fonts
with software and redistributing them, which is why D-020 allows vendoring. It
does *not* make them a product: selling the font files as a standalone
downloadable asset is a different act from shipping software that contains them.
The boundary the code enforces — package resource, never project asset — happens
to be exactly the right boundary for that distinction.

---

## Summary

| Requirement | Status | Correction needed |
|---|---|---|
| R1 CLI-independent | **satisfied** | none |
| R2 per-customer brands | **satisfied in structure** | tenant identity and isolation, if multi-tenant |
| R3 exportable artifacts | **media yes, provenance no** | an export manifest |
| R4 cost attribution | **nothing exists** | attach at first metered operation |
| R5 rights granularity | **not satisfied** | two permission flags, human-approved |
| R6 bundled resources | **satisfied, tested** | none |

Two require schema changes (R3, R5), two require nothing until a product exists
(R2, R4), and two are already right (R1, R6). None is blocking, and none should
be built speculatively.

---

## Planned commercial roadmap — S0 to S7

**Planned, not authorized.** Every stage below is subject to revision and
assumes the owner decides to pursue a paid service at all. Ordering reflects
dependency, not commitment. Nothing in S1 onward may begin without explicit
authorization, and several stages depend on milestones (M1–M8) that do not exist
yet.

| Stage | Scope | Depends on |
|---|---|---|
| **S0 — Architectural review** · *complete* | This document. Assess the six requirements, record conflicts, change no code. | M0.3 |
| **S1 — Export boundary** | An `export` command and an export manifest (R3): files, checksums, rights basis, permitted use. Local only; produces a directory and an archive, as `review_package.py` does informally today. | R3 |
| **S2 — Rights granularity** | The two permission flags (R5), human-approved, with an export path that refuses anything not affirmatively cleared for standalone redistribution. | S1, M0.4 |
| **S3 — Cost attribution** | A per-operation cost record, introduced *with* the first metered dependency and not before (R4). | first paid dependency |
| **S4 — Multi-tenant configuration** | Tenant identity, per-tenant workspaces, isolation guarantees and quotas (R2). | S1 |
| **S5 — Service boundary** | A documented API surface over the existing library, local-first and offline-capable. No web server in this stage: the deliverable is the boundary, not the transport. | S4 |
| **S6 — Delivery** | Hosting, authenticated download, and the operational apparatus that implies. Requires a security review that has not been scoped. | S2, S5 |
| **S7 — Billing** | Metering, payments, subscriptions. Requires S3 and a commercial decision no engineering milestone can make. | S3, S6 |

**What is explicitly not on this roadmap:** cloud rendering, customer accounts
before S4, any publishing integration, and anything that would make a container
a runtime requirement. The local-first architecture is preserved throughout;
S5's boundary is a seam, not a migration.
