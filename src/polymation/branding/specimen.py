"""The 30-second creative specimen, and what it is blocked on.

§10 of the M0.3.2 assignment asks for a specimen that "feels like an excerpt
from an actual Polymation video rather than a sequence of template
demonstrations". §9 forbids presenting synthetic geometric fixtures as evidence
of creative quality, and requires that missing creative inputs be reported
explicitly.

Those two together mean the specimen **cannot be produced from anything this
repository can generate**. A gradient with circles on it is not gameplay
footage, and dressing one up as a creative specimen is the exact mistake §9
names. So this module does the part that is possible: it declares what the
specimen needs, checks what a project actually has, and reports the gap.

When the owner supplies approved imagery, :func:`build_specimen` composes it.
Until then :func:`check_readiness` says what is missing and why, and nothing
renders a specimen.

Nothing here downloads anything. Franchise media is acquired by a human who has
established the rights, which is a judgement the platform records and never
makes (see `docs/MEDIA_RIGHTS.md`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from polymation.schemas.assets import AssetCategory, AssetCollection, AssetType
from polymation.schemas.rights import ReviewStatus, RightsBasis, RightsLedger


class InputKind(str, Enum):
    """What a specimen beat needs, in terms the operator supplies."""

    SUBJECT_IMAGERY = "subject_imagery"
    GAMEPLAY_OR_ANIME_MEDIA = "gameplay_or_anime_media"
    ANNOTATION_SUBJECT = "annotation_subject"
    COMPARISON_PAIR = "comparison_pair"
    CLOSING_IMAGERY = "closing_imagery"
    NARRATION = "narration"
    MUSIC = "music"


@dataclass(frozen=True)
class RequiredInput:
    """One creative input the specimen needs, and what would satisfy it."""

    kind: InputKind
    #: Which beat of the specimen needs it.
    beat: str
    #: Asset categories that could satisfy it.
    categories: tuple[AssetCategory, ...]
    #: Asset types that could satisfy it.
    types: tuple[AssetType, ...]
    #: How many distinct assets are needed.
    count: int = 1
    #: Whether the specimen can be produced without it.
    optional: bool = False
    #: What the operator has to do, in plain terms.
    guidance: str = ""

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable form."""
        return {
            "kind": self.kind.value,
            "beat": self.beat,
            "categories": [category.value for category in self.categories],
            "types": [asset_type.value for asset_type in self.types],
            "count": self.count,
            "optional": self.optional,
            "guidance": self.guidance,
        }


#: What a 30-second specimen needs, derived from §10's required beats.
#:
#: Narration is listed and **optional**, because §10 permits substituting a
#: synthetic tone provided the limitation is identified. It is not permitted to
#: pretend otherwise, so a specimen built without narration reports that it has
#: none rather than describing a tone as narration.
SPECIMEN_INPUTS: tuple[RequiredInput, ...] = (
    RequiredInput(
        kind=InputKind.SUBJECT_IMAGERY,
        beat="imagery-led opening hook",
        categories=(AssetCategory.IMAGES, AssetCategory.FOOTAGE),
        types=(AssetType.IMAGE, AssetType.VIDEO),
        guidance=(
            "One striking still or clip of the subject, 16:9 or larger. This is "
            "the hook: it fills the frame while the title sits over it."
        ),
    ),
    RequiredInput(
        kind=InputKind.GAMEPLAY_OR_ANIME_MEDIA,
        beat="clean media presentation",
        categories=(AssetCategory.IMAGES, AssetCategory.FOOTAGE),
        types=(AssetType.IMAGE, AssetType.VIDEO),
        guidance=(
            "Gameplay or anime material shown unbranded, at its native aspect "
            "ratio. 4:3 is welcome — it pillarboxes into the brand surface."
        ),
    ),
    RequiredInput(
        kind=InputKind.ANNOTATION_SUBJECT,
        beat="purposeful visual annotation",
        categories=(AssetCategory.IMAGES, AssetCategory.FOOTAGE),
        types=(AssetType.IMAGE, AssetType.VIDEO),
        guidance=(
            "A still with something specific worth pointing at — a tile seam, a "
            "sprite reuse, an animation shortcut. The annotation needs a real "
            "detail to mark, not a shape to decorate."
        ),
    ),
    RequiredInput(
        kind=InputKind.COMPARISON_PAIR,
        beat="comparison where editorially appropriate",
        categories=(AssetCategory.IMAGES, AssetCategory.FOOTAGE),
        types=(AssetType.IMAGE, AssetType.VIDEO),
        count=2,
        optional=True,
        guidance=(
            "Two stills that are genuinely comparable — matched framing and "
            "capture conditions. Optional: §10 says a comparison only where it "
            "is editorially appropriate, so an unmatched pair is worse than none."
        ),
    ),
    RequiredInput(
        kind=InputKind.CLOSING_IMAGERY,
        beat="brief closing composition",
        categories=(AssetCategory.IMAGES, AssetCategory.FOOTAGE),
        types=(AssetType.IMAGE, AssetType.VIDEO),
        optional=True,
        guidance=(
            "A memorable final image. Optional: the closing can use the opening "
            "imagery, though a distinct one is better."
        ),
    ),
    RequiredInput(
        kind=InputKind.NARRATION,
        beat="spoken narration across the specimen",
        categories=(AssetCategory.NARRATION,),
        types=(AssetType.AUDIO,),
        optional=True,
        guidance=(
            "Recorded narration in the approved voice. Optional only because a "
            "synthetic tone may stand in — but a specimen with a tone must say "
            "so, and is not evidence about the channel's voice."
        ),
    ),
    RequiredInput(
        kind=InputKind.MUSIC,
        beat="music bed",
        categories=(AssetCategory.MUSIC,),
        types=(AssetType.AUDIO,),
        optional=True,
        guidance="Approved or original music. A synthetic tone may stand in.",
    ),
)


@dataclass
class InputStatus:
    """Whether one required input is satisfied, and by what."""

    requirement: RequiredInput
    #: Asset ids that satisfy it, with rights resolved.
    satisfied_by: list[str] = field(default_factory=list)
    #: Asset ids that match but whose rights are unresolved. These do **not**
    #: satisfy the requirement: a specimen is a creative artefact for review,
    #: and showing material whose rights nobody has established is exactly what
    #: `MEDIA_RIGHTS.md` exists to prevent.
    blocked_by_rights: list[str] = field(default_factory=list)

    @property
    def satisfied(self) -> bool:
        """Whether enough rights-resolved assets exist."""
        return len(self.satisfied_by) >= self.requirement.count

    @property
    def blocking(self) -> bool:
        """Whether this gap stops the specimen being produced."""
        return not self.satisfied and not self.requirement.optional

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable form."""
        return {
            **self.requirement.to_dict(),
            "satisfied": self.satisfied,
            "satisfied_by": list(self.satisfied_by),
            "blocked_by_rights": list(self.blocked_by_rights),
            "blocking": self.blocking,
        }


@dataclass
class Readiness:
    """Whether the specimen can be produced, and what is missing."""

    statuses: list[InputStatus] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        """Whether every non-optional input is satisfied."""
        return not any(status.blocking for status in self.statuses)

    @property
    def missing(self) -> list[InputStatus]:
        """Required inputs that are not satisfied."""
        return [status for status in self.statuses if status.blocking]

    @property
    def degraded(self) -> list[InputStatus]:
        """Optional inputs that are absent, so the specimen is reduced."""
        return [
            status
            for status in self.statuses
            if not status.satisfied and status.requirement.optional
        ]

    @property
    def rights_blocked(self) -> list[InputStatus]:
        """Inputs where material exists but its rights are unresolved."""
        return [status for status in self.statuses if status.blocked_by_rights]

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable form."""
        return {
            "ready": self.ready,
            "missing_count": len(self.missing),
            "inputs": [status.to_dict() for status in self.statuses],
        }

    def summary(self) -> str:
        """One honest line about whether a specimen can be made."""
        if self.ready:
            reduced = (
                f" Reduced: no {', '.join(s.requirement.kind.value for s in self.degraded)}."
                if self.degraded
                else ""
            )
            return f"Ready: every required creative input is supplied.{reduced}"
        return (
            f"BLOCKED: {len(self.missing)} required creative input(s) not supplied. "
            f"No creative specimen can be produced, and none has been."
        )


def _rights_resolved(ledger: RightsLedger, asset_id: str) -> bool:
    """Whether an asset's rights are settled enough to show in a specimen.

    ``ORIGINAL_WORK``, ``LICENSED`` and ``PUBLIC_DOMAIN`` pass only once a human
    has reviewed them. A basis is a claim about provenance, never a permission
    (see `MEDIA_RIGHTS.md`), so nothing here infers approval from a basis.
    """
    for record in ledger.records:
        if record.asset_id != asset_id:
            continue
        if record.review_status is not ReviewStatus.APPROVED:
            return False
        return record.basis in (
            RightsBasis.ORIGINAL_WORK,
            RightsBasis.LICENSED,
            RightsBasis.PUBLIC_DOMAIN,
        )
    return False


def check_readiness(assets: AssetCollection, rights: RightsLedger) -> Readiness:
    """Check a project's assets against what the specimen needs.

    Matching is by category and type, which is as far as metadata can go: no
    check can tell whether a still is *striking*, whether two images are
    genuinely comparable, or whether a detail is worth annotating. Those are the
    judgements that make this a creative deliverable, and they are the owner's.
    A green result here means the specimen can be *built*, not that it is good.
    """
    readiness = Readiness()

    for requirement in SPECIMEN_INPUTS:
        status = InputStatus(requirement=requirement)
        for asset in assets.assets:
            if asset.category not in requirement.categories:
                continue
            if asset.asset_type not in requirement.types:
                continue
            if _rights_resolved(rights, asset.asset_id):
                status.satisfied_by.append(asset.asset_id)
            else:
                status.blocked_by_rights.append(asset.asset_id)
        readiness.statuses.append(status)

    return readiness
