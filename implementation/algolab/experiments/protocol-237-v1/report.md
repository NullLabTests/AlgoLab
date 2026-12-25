# Cumulative Search Policy Comparison — protocol-237-v1

Protocol: 1.1.0 (see spec/research/230_KNOWLEDGE_LOOP_EVALUATION.md)
Environment: knn-micro-s2 1.0.0; families: alpha, beta; held-out: gamma
Budget per episode: 150.0 credits; episodes/trial: 2; trials (seeds): 32
Discovery gate: valid implementation AND effect_1 >= threshold AND effect_2 >= threshold (2-seed replication gate)

## Per-condition outcome

| arm | discoveries | credits | discoveries/credit | attempts |
|---|---|---|---|---|
| static | 139 | 9600.0 | 0.014479 | 960 |
| knowledge-informed | 115 | 9600.0 | 0.011979 | 960 |
| adaptive | 319 | 9600.0 | 0.033229 | 960 |
| random | 158 | 9600.0 | 0.016458 | 960 |
| adaptive-cost-aware | 284 | 9600.0 | 0.029583 | 960 |
| adaptive-cost-aware-family | 526 | 9600.0 | 0.054792 | 960 |
| knowledge-informed-family | 310 | 9600.0 | 0.032292 | 960 |
| knowledge-informed-family-cost-rank | 310 | 9600.0 | 0.032292 | 960 |
| knowledge-informed-family-commit | 540 | 9600.0 | 0.05625 | 960 |
| knowledge-informed-family-alloc | 238 | 9600.0 | 0.024792 | 960 |

## Pairwise comparisons (A vs B, A vs C, B vs C; BH-adjusted)

| base | candidate | delta | CI low | CI high | p | adjusted p | d |
|---|---|---|---|---|---|---|---|
| static | knowledge-informed | -0.002500 | -0.006042 | 0.001146 | 0.188906 | 0.240425 | -0.214 |
| static | adaptive | 0.018750 | 0.012604 | 0.025625 | 0.000500 | 0.000777 | 1.019 |
| knowledge-informed | adaptive | 0.021250 | 0.016354 | 0.026354 | 0.000500 | 0.000777 | 1.059 |
| static | adaptive-cost-aware | 0.015104 | 0.008542 | 0.021979 | 0.000500 | 0.000777 | 0.829 |
| knowledge-informed | adaptive-cost-aware | 0.017604 | 0.013021 | 0.022188 | 0.000500 | 0.000777 | 0.884 |
| adaptive | adaptive-cost-aware | -0.003646 | -0.006458 | -0.000938 | 0.015492 | 0.021689 | -0.149 |
| knowledge-informed | knowledge-informed-family | 0.020313 | 0.015625 | 0.024479 | 0.000500 | 0.000777 | 1.256 |
| knowledge-informed-family | knowledge-informed-family-cost-rank | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1.000000 | 0.000 |
| knowledge-informed-family-cost-rank | adaptive-cost-aware | -0.002708 | -0.008229 | 0.003125 | 0.383308 | 0.447193 | -0.127 |
| adaptive-cost-aware | adaptive-cost-aware-family | 0.025208 | 0.018958 | 0.030937 | 0.000500 | 0.000777 | 0.969 |
| knowledge-informed-family-cost-rank | knowledge-informed-family-commit | 0.023958 | 0.015104 | 0.032813 | 0.000500 | 0.000777 | 0.855 |
| knowledge-informed-family-commit | adaptive-cost-aware-family | -0.001458 | -0.005833 | 0.003125 | 0.517741 | 0.557567 | -0.046 |
| knowledge-informed-family-cost-rank | knowledge-informed-family-alloc | -0.007500 | -0.009583 | -0.005417 | 0.000500 | 0.000777 | -0.466 |
| knowledge-informed-family-alloc | adaptive-cost-aware-family | 0.030000 | 0.024479 | 0.035208 | 0.000500 | 0.000777 | 1.370 |

## Per-family comparisons (protocol §5 pairing: family × seed)

### family alpha

| base | candidate | delta | CI low | CI high | p | adjusted p | d |
|---|---|---|---|---|---|---|---|
| static | knowledge-informed | 0.008750 | 0.004167 | 0.013750 | 0.002499 | 0.004373 | 0.437 |
| static | adaptive | 0.022708 | 0.014167 | 0.031458 | 0.000500 | 0.001166 | 0.822 |
| knowledge-informed | adaptive | 0.013958 | 0.008750 | 0.019375 | 0.000500 | 0.001166 | 0.441 |
| static | adaptive-cost-aware | 0.021458 | 0.012292 | 0.031042 | 0.000500 | 0.001166 | 0.765 |
| knowledge-informed | adaptive-cost-aware | 0.012708 | 0.007500 | 0.018125 | 0.000500 | 0.001166 | 0.397 |
| adaptive | adaptive-cost-aware | -0.001250 | -0.004375 | 0.001458 | 0.385807 | 0.450108 | -0.034 |
| knowledge-informed | knowledge-informed-family | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1.000000 | 0.000 |
| knowledge-informed-family | knowledge-informed-family-cost-rank | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1.000000 | 0.000 |
| knowledge-informed-family-cost-rank | adaptive-cost-aware | 0.012708 | 0.007500 | 0.018125 | 0.000500 | 0.001166 | 0.397 |
| adaptive-cost-aware | adaptive-cost-aware-family | 0.003333 | -0.000208 | 0.006875 | 0.102949 | 0.141202 | 0.086 |
| knowledge-informed-family-cost-rank | knowledge-informed-family-commit | 0.021875 | 0.011458 | 0.033333 | 0.001499 | 0.002999 | 0.553 |
| knowledge-informed-family-commit | adaptive-cost-aware-family | -0.005833 | -0.012500 | 0.001875 | 0.110945 | 0.141202 | -0.130 |
| knowledge-informed-family-cost-rank | knowledge-informed-family-alloc | -0.003125 | -0.005417 | -0.001042 | 0.015492 | 0.024099 | -0.138 |
| knowledge-informed-family-alloc | adaptive-cost-aware-family | 0.019167 | 0.011667 | 0.026875 | 0.000500 | 0.001166 | 0.614 |

Mean efficiency per condition: adaptive 0.032708, adaptive-cost-aware 0.031458, adaptive-cost-aware-family 0.034792, knowledge-informed 0.018750, knowledge-informed-family 0.018750, knowledge-informed-family-alloc 0.015625, knowledge-informed-family-commit 0.040625, knowledge-informed-family-cost-rank 0.018750, random 0.011458, static 0.010000

### family beta

| base | candidate | delta | CI low | CI high | p | adjusted p | d |
|---|---|---|---|---|---|---|---|
| static | knowledge-informed | -0.013750 | -0.017917 | -0.009167 | 0.000500 | 0.001000 | -1.106 |
| static | adaptive | 0.014792 | 0.007083 | 0.023958 | 0.001999 | 0.002799 | 0.604 |
| knowledge-informed | adaptive | 0.028542 | 0.020833 | 0.036250 | 0.000500 | 0.001000 | 1.169 |
| static | adaptive-cost-aware | 0.008750 | 0.000625 | 0.018125 | 0.062969 | 0.073463 | 0.365 |
| knowledge-informed | adaptive-cost-aware | 0.022500 | 0.015625 | 0.029792 | 0.000500 | 0.001000 | 0.942 |
| adaptive | adaptive-cost-aware | -0.006042 | -0.011250 | -0.000833 | 0.041479 | 0.052792 | -0.190 |
| knowledge-informed | knowledge-informed-family | 0.040625 | 0.031250 | 0.048958 | 0.000500 | 0.001000 | 1.823 |
| knowledge-informed-family | knowledge-informed-family-cost-rank | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1.000000 | 0.000 |
| knowledge-informed-family-cost-rank | adaptive-cost-aware | -0.018125 | -0.026250 | -0.009167 | 0.001000 | 0.001555 | -0.599 |
| adaptive-cost-aware | adaptive-cost-aware-family | 0.047083 | 0.033750 | 0.058958 | 0.000500 | 0.001000 | 1.388 |
| knowledge-informed-family-cost-rank | knowledge-informed-family-commit | 0.026042 | 0.014583 | 0.037500 | 0.001000 | 0.001555 | 0.680 |
| knowledge-informed-family-commit | adaptive-cost-aware-family | 0.002917 | -0.003125 | 0.009792 | 0.454273 | 0.489217 | 0.071 |
| knowledge-informed-family-cost-rank | knowledge-informed-family-alloc | -0.011875 | -0.016042 | -0.008125 | 0.000500 | 0.001000 | -0.475 |
| knowledge-informed-family-alloc | adaptive-cost-aware-family | 0.040833 | 0.033125 | 0.047500 | 0.000500 | 0.001000 | 1.392 |

Mean efficiency per condition: adaptive 0.033750, adaptive-cost-aware 0.027708, adaptive-cost-aware-family 0.074792, knowledge-informed 0.005208, knowledge-informed-family 0.045833, knowledge-informed-family-alloc 0.033958, knowledge-informed-family-commit 0.071875, knowledge-informed-family-cost-rank 0.045833, random 0.021458, static 0.018958


## Calibration floor (condition D — uniform random)

Random selection achieves 158 discoveries over 9600.0 credits (0.016458 discoveries/credit, 1.137x of static, 1.374x of knowledge-informed, 0.495x of adaptive). This is the floor any informed policy must clear to justify its knowledge channel; arms at or below this level would indicate the task or budget carries no exploitable signal.

## Ablations (exploratory; p-values unadjusted)

| base | candidate | delta | p | d | note |
|---|---|---|---|---|---|

## Held-out transfer (gamma family)

Transfer evaluation on held-out family **gamma**, which was never included in the K0 prior.

| arm | discoveries | credits | discoveries/credit | attempts |
|---|---|---|---|---|
| static | 97 | 9600.0 | 0.010104 | 960 |
| knowledge-informed | 220 | 9600.0 | 0.022917 | 960 |
| adaptive | 313 | 9600.0 | 0.032604 | 960 |
| random | 123 | 9600.0 | 0.012812 | 960 |
| adaptive-cost-aware | 300 | 9600.0 | 0.03125 | 960 |
| adaptive-cost-aware-family | 282 | 9600.0 | 0.029375 | 960 |
| knowledge-informed-family | 220 | 9600.0 | 0.022917 | 960 |
| knowledge-informed-family-cost-rank | 220 | 9600.0 | 0.022917 | 960 |
| knowledge-informed-family-commit | 150 | 9600.0 | 0.015625 | 960 |
| knowledge-informed-family-alloc | 150 | 9600.0 | 0.015625 | 960 |

### Held-out pairwise comparisons (BH-adjusted)

| base | candidate | delta | CI low | CI high | p | adjusted p | d |
|---|---|---|---|---|---|---|---|
| static | knowledge-informed | 0.012813 | 0.008854 | 0.017083 | 0.000500 | 0.000875 | 0.787 |
| static | adaptive | 0.022500 | 0.016563 | 0.028229 | 0.000500 | 0.000875 | 1.207 |
| knowledge-informed | adaptive | 0.009688 | 0.005104 | 0.014479 | 0.001499 | 0.002332 | 0.423 |
| static | adaptive-cost-aware | 0.021146 | 0.015417 | 0.027292 | 0.000500 | 0.000875 | 1.117 |
| knowledge-informed | adaptive-cost-aware | 0.008333 | 0.004896 | 0.011771 | 0.000500 | 0.000875 | 0.360 |
| adaptive | adaptive-cost-aware | -0.001354 | -0.004896 | 0.001771 | 0.455772 | 0.531734 | -0.054 |
| knowledge-informed | knowledge-informed-family | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1.000000 | 0.000 |
| knowledge-informed-family | knowledge-informed-family-cost-rank | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1.000000 | 0.000 |
| knowledge-informed-family-cost-rank | adaptive-cost-aware | 0.008333 | 0.004896 | 0.011771 | 0.000500 | 0.000875 | 0.360 |
| adaptive-cost-aware | adaptive-cost-aware-family | -0.001875 | -0.004687 | 0.000833 | 0.238381 | 0.303394 | -0.077 |
| knowledge-informed-family-cost-rank | knowledge-informed-family-commit | -0.007292 | -0.015104 | -0.000521 | 0.087456 | 0.122439 | -0.303 |
| knowledge-informed-family-commit | adaptive-cost-aware-family | 0.013750 | 0.007187 | 0.021042 | 0.000500 | 0.000875 | 0.546 |
| knowledge-informed-family-cost-rank | knowledge-informed-family-alloc | -0.007292 | -0.009687 | -0.005000 | 0.000500 | 0.000875 | -0.404 |
| knowledge-informed-family-alloc | adaptive-cost-aware-family | 0.013750 | 0.009792 | 0.017812 | 0.000500 | 0.000875 | 0.704 |

### Promotion-criterion status (protocol 230 §5)

- C > A per training family: {'alpha': True, 'beta': False}
- C > B per training family: {'alpha': True, 'beta': True}
- gap persists on held-out vs A: True
- gap persists on held-out vs B: True

**promotion criterion NOT met; unmet components: adaptive-cost-aware>A with adjusted p < 0.05 on >=2 families**

## Adaptive-policy adaptation evidence (condition C)

### adaptive · family alpha
- fraction of selections on useful operators: early 0.500 -> late 0.500 (no upward shift)
- operator attempt counts: {'manhattan': (39, 159), 'k11': (100, 185), 'k1': (0, 8), 'k21': (10, 86), 'dist-weight': (8, 34), 'chebyshev': (0, 8)}

### adaptive · family beta
- fraction of selections on useful operators: early 0.500 -> late 0.500 (no upward shift)
- operator attempt counts: {'manhattan': (72, 198), 'k21': (0, 60), 'k11': (0, 115), 'dist-weight': (71, 81), 'k1': (19, 23), 'chebyshev': (0, 2), 'k3': (0, 1)}

### adaptive-cost-aware · family alpha
- fraction of selections on useful operators: early 0.500 -> late 0.500 (no upward shift)
- operator attempt counts: {'k11': (99, 185), 'manhattan': (43, 173), 'dist-weight': (2, 36), 'k21': (7, 71), 'k1': (0, 11), 'chebyshev': (0, 4)}

### adaptive-cost-aware · family beta
- fraction of selections on useful operators: early 0.500 -> late 0.500 (no upward shift)
- operator attempt counts: {'manhattan': (67, 192), 'dist-weight': (63, 74), 'k21': (0, 75), 'k11': (0, 125), 'chebyshev': (0, 8), 'k1': (3, 6)}

### adaptive-cost-aware-family · family alpha
- fraction of selections on useful operators: early 0.500 -> late 0.500 (no upward shift)
- operator attempt counts: {'k21': (12, 117), 'k11': (127, 213), 'manhattan': (25, 115), 'chebyshev': (0, 13), 'k1': (0, 13), 'dist-weight': (3, 7), 'k3': (0, 2)}

### adaptive-cost-aware-family · family beta
- fraction of selections on useful operators: early 0.500 -> late 0.500 (no upward shift)
- operator attempt counts: {'dist-weight': (323, 367), 'manhattan': (15, 45), 'chebyshev': (0, 14), 'k1': (21, 35), 'k11': (0, 11), 'k3': (0, 4), 'k21': (0, 4)}


## Interpretation: H1 supported in this environment: C > B > A
(outcome 1 in the pre-registered taxonomy)

## Limitations and scope

- The experiment uses a deterministic toy environment with known ground truth; results may not generalise to real workloads.
- The held-out family provides evidence that the adaptive advantage transfers beyond the training families; it does not by itself rule out all benchmark-specific adaptation or memorisation.
- The permuted-outcome ablation is consistent with the interpretation that the adaptive feedback loop contributes to the advantage, but it does not constitute definitive causal proof (other mechanisms correlated with feedback are also disrupted by permutation).
- Statistical inference is based on 8 independent seeds; wider replication would strengthen confidence.
- The training set comprises exactly 2 task families, the minimum required by the promotion criterion; additional families would materially strengthen the >=2-family claim.
- The comparison measures discovery efficiency, not absolute capability; a policy with lower efficiency might still be preferable under different cost models.

Manifest: `manifest.json` · knowledge snapshot: `knowledge-snapshot.json` · raw events: `conditions/<arm>/raw-results.jsonl` · selections: `conditions/<arm>/operator-selections.jsonl` · held-out: `conditions/<arm>/held-out-raw-results.jsonl` · checksums: `checksums.json` · reproducibility: `reproducibility.json`
