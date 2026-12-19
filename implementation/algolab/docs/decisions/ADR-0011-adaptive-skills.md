# ADR-0011 — Adaptive skills: validated skill learning over experiment evidence

- **Status:** Accepted
- **Date:** 2026-12-19
- **Related:** Adaptive Learning mission, Protocol 246 frozen task/program substrate,
  ADR-0010 (fail-closed promotion), `docs/ADAPTIVE_SKILLS_ARCHITECTURE.md`

## Context

AlgoLab needs a mechanism to accumulate reusable knowledge from experiment
evidence — both positive techniques and negative knowledge about failed
approaches — without silently trusting generated skills, modifying historical
experiments/protocols, leaking holdout data, or allowing uncontrolled execution
of generated code. Existing protocols and evidence bundles must remain untouched
and all changes must be additive and CPU-only.

## Decision

1. Add an isolated `algolab.adaptive_skills` package with a versioned,
   schema-validated skill representation. Skill revisions are immutable JSON
   files (`revisions/<skill_id>/v<version>.json`); lifecycle/validation events
   and stage provenance are append-only sha256 hash-chained JSONL logs. A full
   skill view is projected from revisions + events; historical versions are
   never deleted or overwritten.
2. Lifecycle is fixed to `PROPOSED -> VALIDATING -> VALIDATED -> RETIRED` with
   terminal `REJECTED` paths. Promotion requires an independent validation
   record: validator differs from generator, validation evidence is disjoint
   from generation evidence, validation tasks use fresh seeds outside the
   frozen dev/holdout ranges and do not reuse frozen task IDs or generation
   content, and validation record status must agree with its tests. Negative
   knowledge must both reproduce the observed failure and pass an engine
   guard-only probe that demonstrates actual prevented attempts (zero evals).
3. Extraction always produces `PROPOSED` skills, separates observed outcomes
   from inferred explanations, marks multi-technique records as confounded
   unless attribution was isolated, refuses holdout evidence, and turns failed
   observations into proposed negative knowledge only.
4. Retrieval is a pre-experiment advisory step that scores applicability
   (task family, algorithm class, tags, required feature values), preconditions,
   failure conditions, historical validation effectiveness and status, returns
   evidence/limitations/warnings, and records
   considered/selected/rejected/combined provenance. For a skill ID it considers
   the newest revision allowed by the policy while recording other revisions as
   rejected; trusted retrieval allows only `VALIDATED` skills, non-trusted
   diagnostic retrievals are explicitly labelled `trusted=false` and never feed
   trusted comparisons, and skills are never auto-applied.
5. Composition resolves dependency/component closures with bounded depth/size
   and cycle detection, records component checksums/merge decisions/provenance,
   flattens nested plans to leaf implementations so weights/guards are not
   duplicated, creates a `PROPOSED` composed skill, and requires independent
   validation on a separate fresh split before trusted use. The engine also
   deduplicates repeated component revisions and guards.
6. Skill implementations are declarative whitelists (`feature_priority`,
   `affine_constraint_search`, `negative_guard`, `composed_plan`) interpreted by
   a trusted engine over the frozen Protocol-246 grammar. No generated code is
   executed. Per-task eval budgets are enforced equally across arms; skill
   operations are counted separately and disclosed.
7. Evaluation uses the frozen dev/holdout splits plus fresh validation seed
   offsets (5000, 6000), runs BASELINE, ADAPTIVE and ablations
   (success-only, failure-only, both-no-composition, untrusted all-proposed) on
   untouched holdout tasks with paired task-level statistics and descriptive
   bootstrap intervals. A fail-closed, read-only bundle audit verifies
   checksums, hash chains, budget/trust invariants, pre-evaluation holdout
   leakage, row uniqueness/completeness, and consistency of summary/analysis/
   validation-rate aggregates with raw results and skills.
8. The run is reproducible via `scripts/run_adaptive_skills_experiment.py` with
   a fixed timestamp and committed under `experiments/adaptive-skills-v1/`.
   Protocol-246 modules, protocols, bundles and untracked pilot directories are
   not modified.

## Consequences

- Positive: evidence-backed skills are versioned and auditable, negative
  knowledge is explicit, circular validation is structurally blocked, trust
  boundaries are enforced in code and checked by an independent bundle audit,
  and the baseline-vs-adaptive comparison is reproducible and CPU-only.
- Negative / limitations: the first evaluation uses three synthetic task
  families (72 holdout tasks), whitelisted strategy kinds, and no wall-clock
  compute equalization; observed gains come mainly from the arith constraint
  skill, feature-priority skills have modest interval-spanning gains and some
  regressions, composition adds no holdout gain beyond flattening, and negative
  guards did not increase solve rate.
- Alternatives rejected: trusting generated skills directly (violates
  validation requirement); allowing arbitrary generated Python (unsafe and
  non-deterministic); importing external agent/RAG frameworks or paid APIs
  (violates CPU-only/local/no-network constraint); writing into existing
  Protocol-246 protocols or bundles (violates historical preservation).
