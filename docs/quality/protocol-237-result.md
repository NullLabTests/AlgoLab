# Protocol 237 — Second-Substrate Transfer Result (S2)

- **Date:** 2026-12-25
- **Protocol spec (pre-registered):**
  `spec/research/237_SECOND_SUBSTRATE_TRANSFER.md`
- **Sealed bundle:** `implementation/algolab/experiments/protocol-237-v1/`
- **Grid:** workload `s2` (alpha = iris 150×4; beta = digits-300 300×64;
  held-out gamma = wine 178×13), 32 trials/family, 2 episodes/trial,
  budget 150 credits, prior 20 attempts/family, seeds prior/analysis/base =
  101/11/7, top-k 3, 10 protocol-234 arms, no ablations, all discovery
  margins 0.005, workload/task/gate versions 1.0.0.
- **Execution:** 19,240 attempts; measured operator time 1,302.25 s.
- **Registered outcome:** **H1 NOT met → documented negative scoped to S2;
  no promotion claim.** H2 PASS, H3 PASS, H4 FAIL.

## 1. Decision-rule scoreboard

| Hypothesis | Registered test | Verdict |
|---|---|---|
| H1 transfer | C+ (`adaptive-cost-aware`) > static AND C+ > `knowledge-informed`, adjusted p < 0.05 and CI excluding 0 on ≥2 training families, with directional held-out persistence | **NOT met** — alpha passes both comparisons; beta fails C+ > static (adjusted p = 0.07346) |
| H2 format replication | `knowledge-informed-family-commit` (B-com) ≥ `knowledge-informed-family-cost-rank` (B-fam+) directionally on both training families | **PASS** — alpha +0.021875, beta +0.026042 |
| H3 representation | `knowledge-informed-family` (B-fam) > `knowledge-informed` (B pooled) on ≥1 training family, adjusted p < 0.05 | **PASS** — beta +0.040625, adjusted p = 0.001; alpha tie |
| H4 floor | every informed arm > random-arm efficiency (directional) | **FAIL** — on beta, `knowledge-informed` (0.005208) < random (0.021458); all informed arms exceed random on alpha |

Note: the harness's generic `statistics.json.interpretation.verdict` string
("H1 supported in this environment: C > B > A") is a pooled banner, not the
registered per-family decision rule. The sealed
`held-out-statistics.json.claim_readiness` correctly reports
**`claim_ready: false`** with unmet component "adaptive-cost-aware>A with
adjusted p < 0.05 on >=2 families". The scoreboard above applies the frozen
spec §6 rules and governs the scientific interpretation.

## 2. H1 details (the binding failure)

Training families, paired family × seed comparisons (BH-adjusted within
family):

| Family | Comparison | Δ discoveries/credit | 95% CI | Adjusted p |
|---|---|---:|---|---:|
| alpha | C+ − static | +0.021458 | [+0.012292, +0.031042] | 0.001166 |
| alpha | C+ − knowledge-informed | +0.012708 | [+0.007500, +0.018125] | 0.001166 |
| beta | C+ − static | +0.008750 | [+0.000625, +0.018125] | **0.073463** |
| beta | C+ − knowledge-informed | +0.022500 | [+0.015625, +0.029792] | 0.001000 |

The beta C+ − static confidence interval excludes zero, but its
BH-adjusted p-value does not clear the pre-registered 0.05 threshold.
Since H1 requires both comparisons on at least two training families, it is
**not met**; no threshold or component was relaxed post hoc. Held-out wine
does show directional persistence: C+ 0.031250 > static 0.010104 and > B
0.022917. That direction does not override the failed training-family
significance gate.

## 3. Training and held-out efficiency

Training-phase discoveries/credit (pooled over alpha+beta):

| Arm | Discoveries | Efficiency |
|---|---:|---:|
| knowledge-informed-family-commit | 540 | 0.056250 |
| adaptive-cost-aware-family | 526 | 0.054792 |
| adaptive | 319 | 0.033229 |
| knowledge-informed-family | 310 | 0.032292 |
| knowledge-informed-family-cost-rank | 310 | 0.032292 |
| adaptive-cost-aware | 284 | 0.029583 |
| knowledge-informed-family-alloc | 238 | 0.024792 |
| random | 158 | 0.016458 |
| static | 139 | 0.014479 |
| knowledge-informed | 115 | 0.011979 |

Held-out gamma (wine) discoveries/credit:

| Arm | Discoveries | Efficiency |
|---|---:|---:|
| adaptive | 313 | 0.032604 |
| adaptive-cost-aware | 300 | 0.031250 |
| adaptive-cost-aware-family | 282 | 0.029375 |
| knowledge-informed | 220 | 0.022917 |
| knowledge-informed-family | 220 | 0.022917 |
| knowledge-informed-family-cost-rank | 220 | 0.022917 |
| knowledge-informed-family-commit | 150 | 0.015625 |
| knowledge-informed-family-alloc | 150 | 0.015625 |
| random | 123 | 0.012812 |
| static | 97 | 0.010104 |

Exploratory observation (not a registered promotion claim): the held-out
pattern again shows the adaptive arms retaining efficiency while the
in-domain frozen commitment arm drops from best in-domain to near the bottom
on shifted data. This is qualitatively consistent with the 235 insurance
observation, but on S2 the registered H1 gate still fails and H4's floor is
broken by pooled knowledge on beta.

## 4. Provenance and scope

- All 50 checksummed bundle files verify at rest; `reproducibility.json`
  reports all internal manifest/environment checks pass.
- Independent clean-process reproduction (`reproduction-verification.json`,
  written by `scripts/verify_bundle.py`): **REPRODUCED** — integrity 50
  files PASS; re-execution 50 artifacts compared PASS, byte-exact `report.md`
  and raw JSONL streams, zero failures; only the documented wall-clock and
  interpreter-provenance fields were excluded from numeric metadata
  comparison.
- Held-out isolation check: `raw-results.jsonl` for each arm contains only
  alpha/beta trials 0..31; `held-out-raw-results.jsonl` contains only gamma
  trials 0..31.
- Environment metadata records `s2` dataset shapes (iris 150×4, digits-300
  300×64, wine 178×13), 19,240 measured attempts, and 1,302.25 measured
  operator seconds; separate scratch DB and workload key mean no protocol-235
  knowledge carries over.
- Under the pre-registered §6 branch "H1 not met", the result is a documented
  negative scoped to this task surface. It does not establish that the 235
  ordering is substrate-specific beyond S2, and it does not promote any
  policy. Protocol 236's higher-n HPO comparison remains void under its own
  failed machinery control (`docs/quality/protocol-236-control-failure.md`).
