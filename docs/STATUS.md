# STATUS — proven claims, substrates, sample sizes, evidence links

Updated: 2026-12-25 — protocols 239 (transform) and 240 (compose) remain
independently reproduced; the meta-search line now includes protocol 244, a
preregistered **negative transfer** result on real workloads. The protocol-236
designation was resolved (D-2: 236 = higher-N real workload, S2 = protocol 237)
— see `docs/quality/protocol-236-conflict.md`. The full frozen Protocol 236
grid was executed on 2026-12-25, but its pre-registered machinery-invariant
control **failed** (42 beta records in three adaptive arms due to shared
trial RNG across alpha/beta episodes), so the comparison is **void** and its
raw run is archived non-evidence at `experiments/_void/`. Protocol 237's
frozen 32-trial grid was then sealed as `experiments/protocol-237-v1/`; its
registered H1 was **not met** (C+ > static fails BH threshold on beta,
adjusted p = 0.073), so the 235 ordering is not confirmed on the second
substrate; H2/H3 pass, H4 fails. Entry format: **claim** — substrate, n,
register link, evidence bundle.

## toy substrate (deterministic planted-truth generator)

| # | Proven claim | n | Spec | Evidence |
|---|---|---|---|---|
| 1 | Plain Thompson adaptation (C) beats static/random but misses the ≥2-family promotion bar (ties frozen B on beta) | 16 trials/family | `spec/research/230_KNOWLEDGE_LOOP_EVALUATION.md` | `experiments/protocol-230-v1/` |
| 2 | Cost-aware C+ (success-probability-per-credit) meets the promotion bar and transfers to held-out family | 16 trials/family | `spec/research/231_COST_AWARE_SELECTION.md` | `experiments/protocol-230-v2/` |
| 3 | Family-conditioned priors dominate pooled priors for frozen policies | 60 prior attempts/family | `spec/research/232_FAMILY_CONDITIONED_KNOWLEDGE.md` | `experiments/protocol-232-v1/` |
| 4 | Prior quantity (30→240) does not shrink the frozen-vs-adaptive gap (structural, not informational) | 30/60/120/240 | `spec/research/233_PRIOR_SIZE_DOSE_RESPONSE.md` | `experiments/protocol-233-p{30,60,120,240}/` |
| 5 | Decision-rule format: frozen commitment hits the efficiency ceiling; adaptation value = estimation insurance | 30–240/family | `spec/research/234_DECISION_RULE_FORMAT.md` | `experiments/protocol-233-p{30,60,120,240}/` |

## hpo substrate (KNN micro-HPO, sklearn built-ins)

| # | Claim | n | Spec | Evidence |
|---|---|---|---|---|
| 6 | On real KNN hyperparameter search, static < B < C ≈ C+ ordering reproduces on beta; held-out gamma shows the adaptive loop surviving knob inversion (k21 29%→0% for frozen commitment); **strict ≥2-family promotion bar NOT met at n=32** | 32 | `spec/research/235_REAL_WORKLOAD_BRIDGE.md` | `experiments/protocol-235-v1/` |
| 7 | *NO CONFIRMATORY CLAIM — VOID* — powered higher-n replication of finding 6 (protocol 236: trials 32→96, alpha margin 0.005→0.0035; workload/gate versions 1.2.0/1.1.0) executed at the full frozen 96-trial grid, but the pre-registered machinery-invariant control **failed**: 42/4,800 beta control records differ in 3 adaptive arms (shared trial RNG across alpha/beta; Python `betavariate` consumes parameter-dependent draws), so comparison void; all 4,800 gamma records and other 7 arms matched. Raw artifacts preserved only as non-evidence | 96 trials/family (executed; void) | `spec/research/236_HIGHER_N_REAL_WORKLOAD_PROMOTION.md`, `docs/quality/protocol-236-control-failure.md` | `experiments/_void/protocol-236-v1-2026-12-25/` (void, not evidence) |

## s2 substrate (protocol 237, second-substrate transfer; KNN on a shifted sklearn suite)

| # | Claim | n | Spec | Evidence |
|---|---|---|---|---|
| 8 | **Registered negative, H1 NOT met (scoped to S2):** sealed 32-trial grid on iris/digits-300/held-out wine. C+ > static and C+ > knowledge-informed both pass on alpha (adjusted p = 0.00117), but on beta C+ > static misses the 0.05 BH threshold (Δ = +0.008750, CI [0.000625, 0.018125], adjusted p = 0.07346) despite C+ > B passing (adjusted p = 0.001). Held-out directional persistence vs A/B holds. H2 PASS (B-com ≥ B-fam+ both families), H3 PASS (B-fam > pooled B on beta, adjusted p = 0.001), H4 FAIL (`knowledge-informed` 0.005208 < random 0.021458 on beta). No promotion claim. Earlier aborted partial bundle remains archived non-evidence at `experiments/_aborted/protocol-236-v1-2026-09-19/` | 32 trials/family | `spec/research/237_SECOND_SUBSTRATE_TRANSFER.md`, `docs/quality/protocol-237-result.md` | `experiments/protocol-237-v1/` |

## transform substrate (protocol 239, typed feature-transform selection on real data)

| # | Claim | n | Spec | Evidence |
|---|---|---|---|---|
| 9 | On real transform selection (`StandardScaler -> LogisticRegression` head, 14 typed transforms), adaptive and cost-aware arms do **not** meet the ≥2-family promotion bar (A ≈ B ≈ C); the bundle reproduces bit-for-bit apart from its recorded wall-clock field | 8 trials/family | `spec/research/239_TYPED_TRANSFORM_SUBSTRATE.md` | `experiments/protocol-239-v1/` |

## compose substrate (protocol 240, generative composition search on real pipelines)

| # | Claim | n | Spec | Evidence |
|---|---|---|---|---|
| 10 | A closed 585-program grammar (1–3 typed transforms, no repeats) over three sklearn datasets yields **no** significant policy advantage over uniform random program search on distinct-validated-programs/credit in either training family (H1–H5 all false), and **no** arm's champion transfers positively to the held-out family; outcome class **C**. Scoped to this 585-program space, not to knowledge loops in general | 10 trials/family | `spec/research/240_GENERATIVE_COMPOSITION_SEARCH.md` | `experiments/protocol-240-v1/` |

## meta-search substrate (protocol 241, replay-grounded policy improvement)

| # | Claim | n | Spec | Evidence |
|---|---|---|---|---|
| 11 | Exploratory pilot only: no policy beat the fixed baseline on discoveries/credit (all REJECTED_PROSPECTIVE); the preregistered 10-credit budget was below most operator costs. A post-hoc 40-credit diagnostic also found no improvement (cost-aware Δ = −0.006548, p = 0.14). No promotion; replay never used as prospective evidence | 4 trials/family | `spec/research/241_META_SEARCH_POLICY_IMPROVEMENT.md` | `experiments/protocol-241-v1/`, `experiments/protocol-241-v1-diagnostic/` |

## meta-search confirmatory line (protocols 242–243)

| # | Claim | n | Spec | Evidence |
|---|---|---|---|---|
| 12 | Screen with cost-normalised policies and budget matched to operator costs: both cost-aware arms improved prospects and held-out delta, but failed BH-FDR (evolved Δ = +0.020833, CI low +0.003819, q = 0.0907). No promotion | 8 trials/family | `spec/research/242_META_SEARCH_CORRECTED_PROMOTION.md` | `experiments/protocol-242-v1/` |
| 13 | **Promoted (toy substrate only):** fresh-seed confirmatory run of the evolved policy beats fixed baseline: Δ = +0.018720 discoveries/credit (95% CI +0.010324 to +0.027454, p = q = 0.0005, d = 1.01); held-out gamma Δ = +0.021296 (CI low +0.015046, d = 1.38); secondary also positive. All gates passed; replay was diagnostic only | 24 trials/family | `spec/research/243_META_SEARCH_CONFIRMATORY.md` | `experiments/protocol-243-v1/` |
| 14 | **Not demonstrated (real workloads):** the unchanged evolved policy does not transfer to `transform` or `hpo`: prospective Δ = +0.004045 (transform, CI low −0.003175, q = 0.5052) and +0.002500 (hpo, CI low 0, q = 0.5052); both `REJECTED_PROSPECTIVE`, replay diagnostic only; bundle byte-reproduced | 8 trials/family/stage per workload | `spec/research/244_META_SEARCH_REAL_WORKLOAD_TRANSFER.md` | `experiments/protocol-244-v1/`, `implementation/algolab/experiments/protocol-241-final/RESEARCH_REPORT.md` |
| 15 | CI reproduction portable: interpreter version is provenance, BLAS kernel/threads are pinned; portable replay requires exact decisions and derived statistics with a two-CV-sample effect tolerance, while byte-exact identity is reported separately; dedicated pinned `repro` job runs the protocol-240 clean-process test | pinned numeric env | `.github/workflows/ci.yml` | `scripts/verify_bundle.py`, `tests/test_verify_bundle.py`, `tests/test_protocol_240.py` |

## Official milestones (per `planning/MILESTONES.md`)

M0 Delivered · M1 Delivered · **M2 Reference rediscovery — not delivered
(this sprint: slice or `M2_DEFERRED.md`)** · M3 planned (LLM adapter, default
off) · M4 planned · M5 planned (governance-gated).

## Naming

Milestone IDs (M0–M5) are NOT the knowledge-loop protocols. The 230–237
series is the **KL research line**: 236 = higher-N real-workload promotion
(`spec/research/236_HIGHER_N_REAL_WORKLOAD_PROMOTION.md`), 237 = second-substrate
transfer (`spec/research/237_SECOND_SUBSTRATE_TRANSFER.md`). See
`docs/quality/protocol-236-conflict.md`.