# Editorial standard

What a Polymation video must be, and what the software must therefore support.
This is the reference `docs/PROJECT_PLAN.md` M0.4 reviews a pilot against.

**Revised in M0.3.2.** The standard is **entertainment first, education through
entertainment**. The previous version was accurate about the subject and wrong
about the register: it read as a specification for a documentary service, and the
owner's feedback was that the channel must feel like entertainment made by
passionate fans rather than an academic presentation. Accuracy requirements are
unchanged — a conversational voice is not permission to be vague.

---

## 1. Remit

Polymation covers **classic Japanese role-playing games and retro anime**,
primarily **1990–2009**, looking for the shared creative DNA between them:
storytelling, world-building, character development, visual design, animation
technique, soundtrack craft, and the historical and industrial context that
produced them.

The channel's subject is **craft**, not trivia. A video should leave a viewer
understanding *how* something was made or *why* it works, not merely that it
exists — and should be fun to watch while doing it.

**Audience.** Gamers, anime enthusiasts, JRPG fans, retro entertainment
enthusiasts and nerd culture generally. People who already love this material and
want to understand it better. Not researchers, not newcomers who need everything
defined, and not a general audience that has to be sold on the premise.

**Voice.** Enthusiastic, energetic, nostalgic, playful, knowledgeable,
accessible. A friend who knows a lot about this and is excited to show you
something — not a lecturer, and not a hype channel either. Enthusiasm comes from
the material being genuinely interesting, which means the analysis has to be
real.

| Format | Duration | Purpose |
|---|---|---|
| Standard | 120–300 s | A complete argument with evidence |
| Short | 30–60 s | One hook, one idea, one payoff |

Enforced as a warning by `polymation validate`, not a hard error — an
out-of-band duration is an editorial judgement, not a corrupt file.

---

## 2. Principles

**Curiosity.** Start from a real question, not a ranking. "Why does Chrono
Trigger's world feel continuous?" is a video. "Top 10 SNES RPGs" is not.

**Accuracy.** Every factual claim is sourced, and a claim and its source are
stored together (`FactualClaim`). Where the record is genuinely contested, say
so on screen rather than picking the convenient version. Prefer primary sources:
developer interviews, production materials, contemporaneous press. Wiki text and
fan-compiled trivia are leads, not citations.

**Brevity.** Two to five minutes forces a single argument. Cut anything that
does not serve it. Restating the premise is not development.

**Originality.** The analysis must be ours. Observations borrowed from existing
video essays or articles are either credited explicitly or cut. Reaching the
same conclusion as someone else independently is fine; reproducing their framing
is not.

**Nostalgia, used honestly.** Affection for the era is the reason the channel
exists. It is not an argument. "This was better" needs evidence about craft, not
a feeling about childhood.

**Meaningful creative analysis.** The standing test for any script: *does this
tell a viewer something they could not get from the box art and a plot summary?*
If not, it is not finished.

---

## 3. Content pillars

| Pillar | `content_pillar` | What it is |
|---|---|---|
| Story and World Deep Dives | `story_world_deep_dive` | How a specific work builds its world, characters or narrative structure |
| Design and Craft Breakdowns | `design_craft_breakdown` | Mechanics, art direction, animation technique, sound design, UI |
| Era Spotlights and Comparisons | `era_spotlight` | Cross-work and cross-medium patterns, industrial and historical context |
| Short-Form Hooks | `short_form_hook` | One sharp observation, 30–60 s |

Subjects: `jrpg`, `anime`, `crossover` (where the two genuinely intersect),
`industry_history`.

`crossover` requires an actual connection — shared staff, shared studio, a
documented influence, a technique that moved between media. Two works being
contemporaneous is not a crossover.

---

## 4. Structure

A standard video:

1. **Hook** (0–15 s) — the question, concretely. No channel intro before it.
2. **Framing** (15–45 s) — why the question is interesting, what will be shown.
3. **Development** (45 s – 4 min) — two to four beats, each with evidence.
4. **Payoff** (final 20–40 s) — the answer, and what it implies more broadly.

A short: hook in the first three seconds, one idea, one payoff. No preamble.

A narration scene is one beat. It may need several visual shots, or one shot may
span several beats — the schemas keep narration scenes and visual shots separate
precisely so the edit is not forced to match the script one-to-one.

---

## 5. Narration

**The register, by example.** This is the difference the M0.3.2 revision is
about, and it is easier to show than to specify.

Rejected:

> "Chrono Trigger's approach to narrative progression demonstrates a
> sophisticated integration of character development and interactive
> world-building."

Preferred:

> "Chrono Trigger does something that a lot of modern RPGs still struggle with.
> It makes you want to explore without drowning you in side quests or a map
> covered in question marks. And somehow, it pulled this off back in 1995."

Both say something true. The first says it *about* the audience; the second says
it *to* them. Note what the second does: a concrete comparison to something the
viewer has felt, a specific mechanism, and a date that lands as a surprise. It is
not less rigorous — it is the same claim, earned.

**Rules.**

- Written to be spoken. Read it aloud; if it trips, rewrite it.
- Plain language, and contractions are fine. "It doesn't" beats "it does not".
- Short sentences. One idea each. A sentence that needs a comma splice to hold
  together is two sentences.
- Say the specific thing. "A map covered in question marks" beats "excessive
  waypoint density"; "it pulled this off in 1995" beats "the implementation
  predates comparable systems".
- **No academic constructions**: "demonstrates a sophisticated integration of",
  "serves to illustrate", "it is worth noting that", "this approach exemplifies".
  If a sentence could open a conference paper, cut it.
- **No manufactured hype either**: no "but what if I told you", no "this changed
  everything forever", no rhetorical questions as filler. Hype and academic
  hedging are the same failure — both substitute tone for substance.
- Enthusiasm is allowed to be explicit. "This still blows my mind" is fine if it
  is true and the next sentence explains why.
- Japanese titles, names and terms are pronounced correctly. Every one gets a
  `PronunciationNote`. Where a work has both an original and a localised title,
  use the one the audience knows and give the other once.
- Narration is `draft` until a human approves it. AI-drafted narration, if ever
  used (M2), stays `draft` until then — approval is a human act.

**What conversational does not license.** This is the part that matters most.

- A date, a studio, a staff credit or a sales figure is still sourced, still
  verified, and still wrong if it is wrong. Casual delivery does not lower the
  bar.
- No invented anecdotes, no "apparently" standing in for a citation, no
  half-remembered development stories presented as fact.
- No exaggerated historical claims. "The first game to do this" needs evidence;
  "one of the first" usually does too. "It felt like nothing else at the time"
  is a claim about reception and needs a source or needs marking as opinion.
- Opinion is welcome and must be audible *as* opinion. "I think this is the best
  use of the mechanic" is fine; "this is the best use of the mechanic" is a claim.

---

## 6. Visuals

**Imagery first.** A video about games and anime should be mostly games and
anime. The composition starts from the footage or artwork; text annotates it.
This inverts the previous standard, which assumed text was the primary element
and treated imagery as support — and produced slides.

- **Every shot earns its place.** Footage that merely fills time is cut.
- **Lead with the subject.** A card with a large empty background is a card
  missing its subject. Templates support full-bleed imagery with text
  protection; use it.
- **Protect text over imagery, do not box it.** A scrim or veil, not a panel
  with a border. `guaranteed_contrast_over_veil` gives a floor that holds over
  any image; an unprotected composition guarantees nothing.
- **Bold typography, concise text.** A title is a statement, not a caption. If a
  card needs a paragraph, it needs narration instead.
- Archival 4:3 material is **pillarboxed, never stretched**, and the bars are
  the brand's own surface rather than black.
- **No unnecessary borders around footage.** Framing is for when the material
  needs separating from the background, not a default.
- Comparisons are fair. Matched capture conditions, no cherry-picked worst case
  against a best case.
- On-screen text is legible at phone size: large enough, high enough contrast,
  on screen long enough to read twice. Checked, not assumed.
- Accent colours direct attention — annotation marks, event ticks, callouts. The
  accents are the channel's energy; use them on purpose, not as decoration that
  obscures the subject.
- Brand colours and typography come from `channels/<id>/brand.yaml`. Code names
  no colour. If a brand font is unavailable, the tooling says so rather than
  implying fidelity.

**Avoid:** corporate slide layouts, large empty backgrounds, excessively
restrained typography, repetitive information cards, academic presentation
conventions, decorative elements that obscure the subject.

---

## 7. Rights discipline

The editorial standard and the rights policy are not separable: a video that
cannot be shown is not finished. Full policy in `docs/MEDIA_RIGHTS.md`.

- Prefer original material: our own graphics, diagrams, typography, music.
- Third-party material requires a documented basis *and* a recorded human
  review. "Everyone else uses it" is not a basis.
- Credit where credit is required, visibly and accurately.
- The software never decides a copyright question. It records evidence so a
  human can.

---

## 8. Accuracy failures

When a published video is wrong:

1. Correct it in the description immediately.
2. If the error is load-bearing for the argument, pin a correction comment.
3. If the video's conclusion does not survive the correction, take it down.

Corrections are not an embarrassment; uncorrected errors are. Accuracy is a
principle, which means it outranks the publishing schedule.

---

## 9. What the channel will not make

- Ranked lists as a substitute for an argument.
- Reaction or commentary over someone else's video.
- Plot recaps with no analysis.
- Engagement-bait titles that the video does not deliver on.
- Anything assembled primarily from material we have no right to use.
- Mass-produced output. The goal is a reusable production engine, not volume.
