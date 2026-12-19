# Adaptive Skills Architecture

- **Status:** Implemented (additive subsystem `algolab.adaptive_skills`)
- **Version:** `adaptive-skills-v1` (`adaptive-skill/1.0` skill schema)
- **ADR:** [ADR-0011](decisions/ADR-0011-adaptive-skills.md)
- **Experiment bundle:** [experiments/adaptive-skills-v1](../experiments/adaptive-skills-v1/)
- **Independent audit:** [docs/audits/adaptive-skills-v1-audit.md](audits/adaptive-skills-v1-audit.md)

## 1. Scope and isolation

The adaptive-skills subsystem is a new package under `src/algolab/adaptive_skills/`.
It does not change Protocol 246, its protocols, task suite, program grammar,
experiment bundles, evidence formats or the HTTP/SQLite services. The
evaluation substrate deliberately reuses the frozen deterministic
`algolab.collab_p246.tasks` and `algolab.collab_p246.programs` modules read-only.
All runs are CPU-only, deterministic with a fixed timestamp, require no network
or paid API, and use no telemetry.

The package is composed of:

| Module | Responsibility |
| --- | --- |
| `models.py` | Skill schema validation, lifecycle state machine, condition matching, immutable revision checksum. |
| `provenance.py` | Canonical JSON and append-only sha256 hash-chained JSONL logs. |
| `store.py` | Write-once revision store, event replay projection, version/dependency cycle checks, lifecycle transitions, validation recording, integrity verification. |
| `extraction.py` | Structured experiment evidence to PROPOSED skills, separating observed vs inferred, flagging confounded attribution, negative knowledge proposals, holdout refusal. |
| `validation.py` | Independent validation on fresh splits (positive/no-regression, negative failure reproduction, composed validation), circular-validation guards, lifecycle transitions. |
| `retrieval.py` | Pre-experiment retrieval with applicability/precondition/failure-condition checks, validated-only trust policy, considered/selected/rejected/combined provenance, negative warnings. |
| `composition.py` | Bounded dependency closure, cycle detection, merge decisions, composed PROPOSED skill creation with provenance; independent validation is mandatory afterwards. |
| `engine.py` | Trusted declarative adapters over the frozen grammar, per-task eval-budget enforcement, guard semantics, verification checks, skill_ops accounting. |
| `evaluation.py` | Reproducible pipeline building dev evidence, validating, retrieving/composing, running held-out BASELINE/ADAPTIVE/ablations, paired task statistics, artifact export. |
| `audit.py` | Fail-closed verification of an exported bundle (checksums, hash chains, lifecycle/trust invariants, leakage checks, budget invariants). |

## 2. Skill representation and versioning

A skill revision is immutable JSON containing at least:

- `schema_version`, `skill_id`, `version`, `name`, `description`, `created_at`,
  `source_experiment_ids`, `source_protocol_ids`;
- `generation` (`generator`, `generated_at`, `generation_evidence_refs`, and optional
  confounded/composition metadata);
- `observed_outcomes` (structured observations) and `inferred_explanations`
  (interpretations), kept as separate fields;
- `preconditions`, `applicability` (`task_families`, `algorithm_classes`, `tags`,
  `features`), `instructions`, optional `implementation`;
- `expected_benefits`, `limitations`, `failure_conditions`, `dependencies`,
  `evidence_refs`, `skill_kind` (`technique`, `negative_knowledge`, `composed`),
  `negative_knowledge`, `composition`, `change_summary`.

Lifecycle state, validation history, version history and `updated_at` are
reconstructed from the append-only event log rather than overwritten in revision
files. The revision checksum excludes wall-clock timestamps so identical content
has a stable identity across deterministic runs.

Storage layout:

```
<store>/
  revisions/<skill_id>/v<version>.json   write-once immutable revision
  events.jsonl                           hash-chained lifecycle/validation events
  provenance.jsonl                       hash-chained stage provenance + available skills
```

Creating a version never modifies an existing revision file. Requesting an
existing version raises `ImmutableVersionError`; a new version preserves the old
revision and adds a `version_history` entry. Dependency cycles are rejected at
store write time.

### Lifecycle states

`PROPOSED -> VALIDATING -> VALIDATED -> RETIRED`

`PROPOSED -> REJECTED` (e.g. abandoned before validation) and
`VALIDATING -> REJECTED` (failed validation). `RETIRED` and `REJECTED` are
terminal. Every transition has a reason, evidence refs, actor and timestamp;
promotion to `VALIDATED` requires the latest validation record to be
`VALIDATED`; rejection from `VALIDATING` requires a failing validation record;
retirement requires evidence refs. Historical versions and their events are
never deleted.

## 3. Extraction and negative knowledge

`extract_skills` accepts structured evidence records with `experiment_id`,
`protocol_id`, `evidence_refs`, `techniques`, `observed` and optional
`inferred_explanations`/`task`/`isolated_attribution`. It:

1. rejects any record containing holdout split/labels/refs (`LeakageError`);
2. records observations and inferred explanations separately;
3. always creates `PROPOSED` skills — extraction never validates;
4. marks a proposal as confounded when multiple techniques co-occurred without
   `isolated_attribution=true`, adds explicit limitations/explanations, and never
   attributes shared success to every technique;
5. for observed successful programs of a family, may derive a proposed
   `feature_priority` implementation from feature frequencies, labelling it as
   associative inference requiring validation;
6. emits `generation` provenance linking the generated revision checksum,
   source experiment/protocol, evidence refs and observed/inferred fields;
7. for `negative_knowledge`, captures conditions, observations, evidence refs
   and recommendation. A failed experiment creates only a `PROPOSED` negative
   skill; it cannot be trusted until an independent failure-replication probe
   passes.

## 4. Independent validation

`validation.py` enforces independence structurally in both the validation layer
and `SkillStore.record_validation`:

- validator id must differ from `generation.generator`;
- validation `evidence_refs` must not overlap generation evidence refs;
- `independent=True` is required;
- validation tasks must not be holdout tasks, and validation labels must not
  mention holdout.

Validation tasks are checked structurally, not just by label: they must use
fresh seeds outside the frozen dev/holdout ranges, must not carry frozen
dev/holdout task IDs, must not duplicate one another, and must not appear in the
skill's generation content. Positive skills are validated on fresh seeds (offset
5000; composition-validation offset 6000). Tests require at least two tasks, no
regression relative to baseline, and either a solve-count improvement or a
material (>=10%) eval-cost reduction while preserving solve count, with eval
budgets respected. Negative skills must first reproduce the observed failure
(`<= 0.25` solved rate) on the fresh split, and then pass an actual engine
probe: the guard-only run must abort attempts (counted as prevented) while
spending zero evals. A guard with no measured engine prevention fails
`prevention_available` and is rejected. Thus the naive-enumeration guard
validates, while the reuse guard (which baseline search never invokes) is
rejected rather than trusted as a prevention mechanism. Composed skills are
validated on a separate fresh split and must reference VALIDATED/unchanged
component revisions matching stored checksums. Validation records and
transitions are appended to the hash-chained event log and `validation`
provenance stage. Validation records must also have status consistent with
their test outcomes, and records are schema-checked before lifecycle
transitions so invalid attempts cannot strand a skill in VALIDATING.

## 5. Retrieval before experiments

`retrieve_skills` is invoked before an experiment with a task context that
contains no examples or holdout labels (both are structurally rejected).
It considers all latest skill versions, records each as considered, and filters
on:

- lifecycle status: trusted policy allows only `VALIDATED`;
- dependencies (when requiring validated dependencies);
- applicability: task family, algorithm class, tags, and required feature values
  (`applicability.features` must match the query features);
- preconditions vs failure conditions and negative-knowledge conditions;
- historical validation metrics (negative failure rate, solve delta rate, evals saved);
- positive/composed/negative inclusion policy and score floor;
- selection cap, with a selected composed skill superseding its component skills.

Every decision is persisted as a `retrieval` provenance event containing
considered/selected/rejected skills, scores/rationales, limitations, evidence
refs, warnings and `combined` (the selected multi-skill plan or components of a
selected composed skill). For each skill ID the newest revision allowed by the
policy is considered while older/newer disallowed revisions remain recorded as
considered/rejected. Selection is advisory evidence; nothing is auto-applied.
Negative skills surface their conditions/recommendation/evidence as warnings,
including when bundled inside a selected composed skill. A non-trusted
diagnostic policy can allow PROPOSED skills but is explicitly marked
`trusted=False`, and callers cannot configure a trusted policy to allow
non-VALIDATED statuses.

## 6. Composition

`compose_skills` resolves dependency and composed-component closures with:
bounded recursion (`MAX_COMPOSITION_DEPTH=8`) and node count
(`MAX_COMPOSITION_NODES=32`), cycle detection, checksum verification of nested
components, family compatibility check, and refusal of non-VALIDATED inputs in
trusted composition. Merge decisions (retain priority, retain constraint
search, retain guard, flatten nested plan, sum weights, strategy order,
instructions-only) are recorded deterministically along with component skill
IDs, versions, checksums, roles and evidence refs. Nested composed plans are
flattened to leaf implementations so weights/guards are not double-applied, and
the engine independently deduplicates repeated component revisions and guards
while still enforcing the nesting depth bound. The composed skill is written as
a new `PROPOSED` revision with explicit component provenance; it must pass
independent validation on a separate fresh split before retrieval can select it
in trusted mode.

## 7. Safe skill execution and budget accounting

No skill executes arbitrary code. Validated implementations are declarative,
whitelisted kinds interpreted by `engine.py`:

- `feature_priority`: candidate ordering by learned feature weights, then cost
  and canonical key;
- `affine_constraint_search`: derives affine_mod_offset parameter candidates
  consistent with task examples before fallback (constraint-inference checks are
  counted in `skill_ops`);
- `negative_guard`: forbids a named technique (`naive_enumeration`,
  `reuse_previous_program`);
- `composed_plan`: flattened recursively with a depth limit.

Support for unknown kinds is a hard error. `evaluate_plan_on_tasks` gives every
task the same `budget_per_task`; one candidate program evaluated on one task's
examples consumes one eval unit. Results record `evals_used`, `max_evals`,
`budget_respected`, `skill_ops`, `total_ops`, verified solution replay,
completion, quality, solved-per-100-evals, guards applied and prevented
attempts. A naive-enumeration guard vetoes naive-only search (zero evals, task
unsolved, aborted attempt counted) when no guided positive strategy exists, and
suppresses naive fallback after affine constraint candidates; the reuse guard
is parsed and validated structurally but has no effect because baseline search
never reuses prior programs, and negative skills using it fail validation's
measured-prevention test.

`skill_ops` are reported separately from eval-budget units: equal per-task eval
budgets are enforced, but total compute is not claimed equal. In the arith
family the constraint search spends many inference operations to choose one
candidate; this is explicitly disclosed in `analysis.json`.

## 8. Evaluation design and results

`build_generation_evidence` creates real structured dev-split observations:

- grammar sweeps of dev tasks for `list_transform`/`token_rewrite` successful
  programs -> proposed feature-priority weights;
- a dev trial of constraint search on `arith_compose` and a naive-enumeration
  failure probe -> proposed positive and negative arith skills;
- a fixed-program reuse probe -> proposed negative reuse skill;
- an overbroad negative claim and a harmful strip-digits-first ordering -> both
  validated independently and rejected;
- a two-technique confounded record -> remains PROPOSED (not trusted).

Validation seeds are `FAMILY_BASE_SEEDS + 5000 + i` (24/family); composition
validation uses `+6000 + i`; none overlap dev (`base+0..23`) or holdout
(`base+1000..1023`). Pre-evaluation provenance is scanned for holdout leakage
and retrieval contexts never contain examples/labels. Holdout tasks are touched
only in stage 5.

Six arms run on the frozen 24-per-family holdout suite (72 tasks) at equal
budget 20/task and trial seeds `[101, 103]`:

| Arm | Description | Trusted? |
| --- | --- | --- |
| `BASELINE` | No skills, canonical cost/key program order | yes |
| `ADAPTIVE` | Validated-only retrieval + composition | yes |
| `ABLATION_SUCCESS_ONLY` | Positive validated skills only | yes |
| `ABLATION_FAILURE_ONLY` | Negative validated knowledge only | yes |
| `ABLATION_BOTH_NO_COMPOSITION` | Positive + negative retrieval without composition | yes |
| `ABLATION_ALL_PROPOSED` | Diagnostic allowing PROPOSED skills | no, excluded from trusted comparisons |

### Committed results (`experiments/adaptive-skills-v1`)

Validation rate: 7 VALIDATED, 3 REJECTED, 2 PROPOSED of 12 latest skills
(58.3% validated); composed skills: 3 independently validated.

Mean tasks solved per family run (24 tasks/family; 20 evals/task):

| Condition | Mean solved (ALL) | Solved rate | Mean evals | Mean skill_ops | Mean prevented |
| --- | ---: | ---: | ---: | ---: | ---: |
| BASELINE | 7.333 | 0.3056 | 400.7 | 0 | 0 |
| ADAPTIVE | 15.333 | 0.6389 | 253.7 | 6102.7 | 0 |
| ABLATION_SUCCESS_ONLY | 15.333 | 0.6389 | 253.7 | 6102.7 | 0 |
| ABLATION_FAILURE_ONLY | 6.333 | 0.2639 | 250.7 | 0 | 8.0 |
| ABLATION_BOTH_NO_COMPOSITION | 15.333 | 0.6389 | 253.7 | 6102.7 | 0 |
| ABLATION_ALL_PROPOSED (untrusted) | 14.000 | 0.5833 | 254.3 | 6102.7 | 0 |

Per-family ADAPTIVE vs BASELINE mean tasks solved out of 24:
`arith_compose` 24 vs 3; `list_transform` 10 vs 9; `token_rewrite` 12 vs 10.

Paired per-task comparison (`ADAPTIVE` vs `BASELINE`, seed 101, 72 holdout tasks):
baseline solved 22, candidate solved 46, delta +24 tasks (+0.333 mean solved
probability), descriptive bootstrap 95% interval [0.181, 0.472]. Per-family:
arith +21 [0.708, 1.0], list +1 [-0.208, 0.292], token +2 [-0.083, 0.292].
The overall gain is driven by arith constraint search; list/token gains are
small with intervals spanning zero.

Regression detection: the feature-priority skills introduce 6 task-level
regressions on holdout (4 list_transform, 2 token_rewrite) while solving more
tasks overall; these are disclosed in `analysis.json` and not hidden by the
aggregate gain. Rejected candidates demonstrate degradation detection:
`skill-rejected-token-strip-digits` reduced fresh validation solves 9 -> 7
(delta -2) and failed `no_regression`; the overbroad negative claim failed
failure reproduction (fresh token solve rate 0.375 > 0.25 allowed); and
`skill-negative-avoid-fixed-program-reuse` reproduced its failure (observed
solved rate 0.0833) but measured zero engine prevention, so it failed
`prevention_available` and remained rejected. The untrusted all-proposed arm
drops to 14.0 mean solved (list 9 vs 10, token 9 vs 12) because confounded
unvalidated weights add noise; it is never eligible for trusted arms.

Negative knowledge: the validated naive-enumeration guard prevents 24 naive
attempts per arith holdout run only when no guided positive strategy exists
(`ABLATION_FAILURE_ONLY`, which also loses the 3 baseline arith solves and has
mean solved delta -0.042 overall). With the validated constraint skill present,
the guard does not change solve rate. The reuse candidate is rejected because
baseline search does not reuse previous programs and its guard-only probe
therefore records zero prevented attempts; it is not trusted or selected. In
the pulled-in composed plans the arith composition contains the negative guard
exactly once (`guards_applied = 1`, matching the no-composition ablation).
Negative knowledge did not increase the solve rate in this suite.

Composition vs no composition: `ADAPTIVE` and
`ABLATION_BOTH_NO_COMPOSITION`/`ABLATION_SUCCESS_ONLY` produce identical holdout
outcomes because the composed plan flattens the same validated components;
composition adds provenance and a single independently validated package but no
incremental holdout solve gain here. `verification_success_rate` is 1.0 in all
arms (independent replay of solved programs).

### Reproduction

```bash
cd implementation/algolab
PYTHONPATH=src .venv/bin/python scripts/run_adaptive_skills_experiment.py \
  --out experiments/adaptive-skills-v1 --force \
  --timestamp 2026-12-19T00:00:00+00:00 \
  --trial-seeds 101,103 --bootstrap-iterations 2000
```

The script validates the bundle fail-closed and exports standalone example
packages under `examples/{validated,rejected,proposed}/` plus a representative
provenance example per stage. With the fixed timestamp, two runs produce
byte-identical checksums.

## 9. Limitations and next research phase

- The substrate is three frozen synthetic task families (72 holdout tasks), not
  open-ended real-world tasks. Confidence intervals are descriptive bootstrap
  resamples over paired synthetic tasks, not population claims; trial seeds
  replicate identical deterministic outcomes and no seed-variance significance
  was manufactured.
- List/token feature-priority skills show modest, interval-spanning gains and
  regressions; only the arith constraint skill shows a robust effect.
- Skill implementations are whitelisted declarative adapters; arbitrary
  executable skill code is intentionally unsupported. This bounds what
  composition and validation can express.
- Negative knowledge is evaluated as a guard on strategy selection and
  validation probes, not as a long-horizon repeated-mistake rate across many
  episodes; the reuse guard has no engine behavior and is rejected by
  validation rather than deployed as a warning-only guard.
- Eval-budget equality is enforced, but `skill_ops` (constraint-inference
  checks) differ massively for arith; total compute/time is not equalized and
  wall-clock timing is intentionally excluded from deterministic artifacts.
- Recommended next research phase: evaluate these mechanisms on a second,
  independent task substrate with meaningful control-flow diversity; add
  cost-aware skill selection and a true multi-episode mistake-reuse benchmark;
  test learned repair/composition where component instructions genuinely
  interact rather than flattening; and investigate calibrated confidence/retirement
  policies for skills that later regress.
