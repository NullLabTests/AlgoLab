# Protocol 245 — Collaborative Iterative Strategy Optimization (deterministic, CPU-only)

**Status:** PRE-REGISTERED — frozen before execution.  
**Date frozen:** 2026-12-11  
**Line:** KL/collaboration research line (additive to AlgoLab).  
**Depends on:** AlgoLab execution/provenance/statistics/verifier infrastructure (no rewrite).  

## 1. Question

Can multiple collaborating deterministic strategy agents iteratively improve
problem-solving performance, under fixed budgets and held-out evaluation, more
than (a) a conventional static baseline, (b) a single-agent iterative improver,
and (c) a non-iterative multi-agent baseline?

This protocol tests **deterministic strategy optimization** (versioned policy
search over a fixed task grammar). It does **not** test LLM reasoning, AGI,
autonomous scientific discovery, or recursive self-improvement.

## 2. Task suite (frozen)

Three distinct deterministic task families. Each family has separate
development and held-out instances generated from disjoint seed ranges. Held-out
instances never influence policy generation, selection, modification, or
promotion.

Families (all CPU-only, no network, no proprietary data):
- **F_arith** (arithmetic sequence/program synthesis): map integer input to
  output via a hidden affine/mod rule from a bounded grammar; solved when a
  candidate program matches all examples.
- **F_list** (list transform synthesis): map small integer lists to outputs via
  a hidden list rule (map/filter/aggregate composition) from a bounded grammar.
- **F_string** (string transform synthesis): map short strings to outputs via a
  hidden string rule (case/slice/replace composition) from a bounded grammar.

For each family:
- `dev_tasks`: N_DEV=24 instances, seed range [family_seed, family_seed+N_DEV).
- `holdout_tasks`: N_HOLDOUT=24 instances, seed range [family_seed+1000, +1000+N_HOLDOUT).
- Each task has K_EXAMPLES=5 input/output examples. A task is "solved" if the
  selected program produces correct outputs for all holdout examples of that
  task (dev score uses dev examples only).

Generator code is deterministic and versioned (`collab/tasks.py`, TASK_SUITE_VERSION="1.0.0").

## 3. Strategy representation (what is "improved")

A strategy is a frozen `StrategyPolicy` (structured config, no source rewrite):
- `operator_weights`: per-operator priority weights (float)
- `exploration_epsilon`: [0,0.5]
- `beam_width`: integer in [1,8]
- `cost_penalty`: float >=0 (penalize expensive programs)
- `max_program_len`: 1..MAX_LEN

The solver evaluates candidate programs in an order determined by the strategy
(score = weight - cost_penalty*cost + tie-break), with beam/pruning by
`beam_width` and `max_program_len`. This makes "strategy modification" concrete
and auditable.

## 4. Conditions (4, matched total budget)

All conditions use identical total evaluation budget `BUDGET_EVALS=1200` program
evaluations per trial per condition (counted per evaluation call; ledger
recorded). Collaboration overhead (messages/proposals) is logged but does NOT
consume evaluation budget; evaluation budgets are equalized by construction.

- **C0 conventional_static:** fixed hand-specified baseline strategy (no learning,
  no collaboration, no iteration). Uses full budget as straight deterministic search.
- **C1 single_iterative:** one Proposer agent. R=4 rounds. Each round: evaluate
  current strategy on DEV only, propose modified strategy from dev evidence,
  accept if dev score/credit improves (greedy). Held-out untouched.
- **C2 multi_non_iterative:** Proposer+Critic+Selector run ONE round. Proposer
  proposes based on dev evidence; Critic scores proposal against risks using dev
  evidence references; Selector accepts/rejects by pre-registered rule. No
  further iteration. Remaining budget spent evaluating the selected strategy.
- **C3 multi_iterative:** Proposer+Critic+Selector for R=4 rounds. Each round:
  Proposer proposes from prior evidence; Critic issues structured critique with
  evidence refs and risk score; Selector accepts/rejects/requests revision by
  pre-registered rule; accepted policy becomes next round's current policy.
  All messages append-only. Held-out untouched until final evaluation.

## 5. Collaboration protocol (genuine, auditable)

Roles (distinct responsibilities):
- **Proposer:** observes dev evidence + prior messages; emits `PolicyProposal`
  (new StrategyPolicy, exact diff, rationale, evidence refs, expected effect).
- **Critic:** evaluates proposal against dev evidence; emits `Critique` (risk
  flags, evidence refs, accept/revise/reject recommendation, score). May reject
  for missing evidence, budget risk, or dev-regression risk.
- **Selector:** applies pre-registered selection rule to proposal+critique+dev
  metrics; emits `Decision` (accept/reject/revise, rationale, evidence refs).
  Only Selector can change the active candidate policy.

Required properties:
- Every message is an append-only JSONL record with seq, round, role, type,
  payload, evidence_refs, parent_ids, timestamp_utc, checksum.
- A proposal id is referenced by critique/decision; decisions reference evidence.
- A deterministic decision replay from the log reproduces final selected policy.
- "Collaboration" is counted only when >=2 distinct roles emitted messages that
  were referenced by a later decision in the same round.

## 6. Budgets / controls

- Seeds (deterministic): `trial_seeds = [101, 103, 107, 109, 113]` (N_TRIALS=5).
- ROUNDS=4 for iterative conditions; 1 for C2; 0 for C0.
- Total eval budget per condition per trial: 1200 (equalized). Per-round dev
  eval budget: 150 evals (C1/C3) / 150 (C2 single round) ; final holdout eval
  budget: fixed 600 evals per condition (same heldout tasks, same budget).
  Conventional uses 600 dev-equivalent + 600 holdout-equivalent = 1200.
  (Exact split frozen in manifest; implementation must assert equality.)
- No human intervention; no mid-run tuning; no network.
- Identical task suite, grammar, evaluator, and budgets across conditions.

## 7. Hypotheses and evaluation gates (corrected for 3 families)

Primary metric: `holdout_solved_per_100_evals` per family per trial (higher better).
Secondary: `dev_holdout_gap`, `accepted_proposals`, `rounds_improved`, stability.

For each family f in {F_arith, F_list, F_string} compute paired deltas per trial
seed (same seed, same holdout tasks): delta = C3 - C0 (H1), C3 - C1 (H2), C3 - C2 (H3).

**H1 (primary):** C3 > C0 on >=2 of 3 families with paired bootstrap 95% CI lower
bound > 0 AND BH-FDR q <= 0.05 across the 3 family tests.
**H2 (collaboration value):** C3 > C1 on >=2 of 3 families, same gate.
**H3 (iteration value):** C3 > C2 on >=2 of 3 families, same gate.

Promotion/gate rule: PASS only if CI lower bound > 0 and q <= 0.05 for >=2
families. Any other outcome = FAIL/INCONCLUSIVE for that hypothesis. No "trend"
promotion. Negative result is valid.

## 8. Provenance / independent verification

- Frozen manifest: seeds, budgets, families, grammar version, task counts, code
  revision, command, timestamps.
- Append-only JSONL: messages, proposals, decisions, eval records.
- Raw per-task results JSONL + per-round summaries + aggregate stats JSON.
- Checksums (sha256) for all artifacts; bundle manifest.
- Independent verification: clean-process replay from manifest reproduces metrics
  and checksums (verify command records pass/fail). Verifier writes outside bundle.
- Historical/other experiment bundles are never modified.

## 9. Acceptance gates (must pass before full experiment)

1. Preregistration committed (this file).
2. Task generators/families/seeds/budgets/gates frozen in code+manifest.
3. All existing tests pass; new tests pass.
4. Deterministic reproducibility: two independent dry runs produce identical
   metrics + checksums.
5. Held-out isolation: static analysis/test proves holdout instances never read
   by proposer/critic/selector/strategy update path.
6. Budget enforcement: per-condition eval counts == fixed budget.
7. Append-only communication/proposal provenance: tamper/edit detected; decision
   replay reconstructs final policy.
8. Independent bundle verification passes.

Stop if any gate fails.

## 10. Known limitations (pre-declared)

- Deterministic strategy agents, not LLM agents.
- Small synthetic program-synthesis tasks; not general real-world problem solving.
- Transfer to LLM-based agents is untested (future work).
- Positive result supports bounded claim only; negative result is informative.
