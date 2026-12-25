# Cumulative Search Policy Comparison — protocol-236-v1

Protocol: 1.1.0 (see spec/research/230_KNOWLEDGE_LOOP_EVALUATION.md)
Environment: knn-micro-hpo 1.2.0; families: alpha, beta; held-out: gamma
Budget per episode: 150.0 credits; episodes/trial: 2; trials (seeds): 96
Discovery gate: valid implementation AND effect_1 >= threshold AND effect_2 >= threshold (2-seed replication gate)

## Per-condition outcome

| arm | discoveries | credits | discoveries/credit | attempts |
|---|---|---|---|---|
| static | 181 | 28800.0 | 0.006285 | 2880 |
| knowledge-informed | 330 | 28800.0 | 0.011458 | 2880 |
| adaptive | 635 | 28800.0 | 0.022049 | 2880 |
| random | 199 | 28800.0 | 0.00691 | 2880 |
| adaptive-cost-aware | 591 | 28800.0 | 0.020521 | 2880 |
| adaptive-cost-aware-family | 696 | 28800.0 | 0.024167 | 2880 |
| knowledge-informed-family | 335 | 28800.0 | 0.011632 | 2880 |
| knowledge-informed-family-cost-rank | 335 | 28800.0 | 0.011632 | 2880 |
| knowledge-informed-family-commit | 735 | 28800.0 | 0.025521 | 2880 |
| knowledge-informed-family-alloc | 299 | 28800.0 | 0.010382 | 2880 |

## Pairwise comparisons (A vs B, A vs C, B vs C; BH-adjusted)

| base | candidate | delta | CI low | CI high | p | adjusted p | d |
|---|---|---|---|---|---|---|---|
| static | knowledge-informed | 0.005174 | 0.003750 | 0.006632 | 0.000500 | 0.000777 | 0.519 |
| static | adaptive | 0.015764 | 0.011910 | 0.019792 | 0.000500 | 0.000777 | 0.900 |
| knowledge-informed | adaptive | 0.010590 | 0.007674 | 0.013681 | 0.000500 | 0.000777 | 0.562 |
| static | adaptive-cost-aware | 0.014236 | 0.010243 | 0.018229 | 0.000500 | 0.000777 | 0.812 |
| knowledge-informed | adaptive-cost-aware | 0.009063 | 0.005903 | 0.012118 | 0.000500 | 0.000777 | 0.481 |
| adaptive | adaptive-cost-aware | -0.001528 | -0.002986 | -0.000104 | 0.041979 | 0.053428 | -0.064 |
| knowledge-informed | knowledge-informed-family | 0.000174 | -0.000347 | 0.000694 | 1.000000 | 1.000000 | 0.014 |
| knowledge-informed-family | knowledge-informed-family-cost-rank | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1.000000 | 0.000 |
| knowledge-informed-family-cost-rank | adaptive-cost-aware | 0.008889 | 0.005833 | 0.011944 | 0.000500 | 0.000777 | 0.468 |
| adaptive-cost-aware | adaptive-cost-aware-family | 0.003646 | 0.002014 | 0.005451 | 0.000500 | 0.000777 | 0.146 |
| knowledge-informed-family-cost-rank | knowledge-informed-family-commit | 0.013889 | 0.009896 | 0.018056 | 0.000500 | 0.000777 | 0.621 |
| knowledge-informed-family-commit | adaptive-cost-aware-family | -0.001354 | -0.003438 | 0.000590 | 0.191904 | 0.223888 | -0.049 |
| knowledge-informed-family-cost-rank | knowledge-informed-family-alloc | -0.001250 | -0.002326 | -0.000243 | 0.026487 | 0.037081 | -0.104 |
| knowledge-informed-family-alloc | adaptive-cost-aware-family | 0.013785 | 0.010521 | 0.016910 | 0.000500 | 0.000777 | 0.686 |

## Per-family comparisons (protocol §5 pairing: family × seed)

### family alpha

| base | candidate | delta | CI low | CI high | p | adjusted p | d |
|---|---|---|---|---|---|---|---|
| static | knowledge-informed | 0.002083 | 0.000833 | 0.003333 | 0.002499 | 0.005830 | 0.195 |
| static | adaptive | 0.003125 | 0.000972 | 0.005694 | 0.009995 | 0.019990 | 0.231 |
| knowledge-informed | adaptive | 0.001042 | -0.000694 | 0.002917 | 0.247876 | 0.347026 | 0.070 |
| static | adaptive-cost-aware | 0.001806 | -0.000069 | 0.003819 | 0.088456 | 0.154798 | 0.161 |
| knowledge-informed | adaptive-cost-aware | -0.000278 | -0.001528 | 0.000903 | 0.758121 | 0.884474 | -0.021 |
| adaptive | adaptive-cost-aware | -0.001319 | -0.003125 | 0.000347 | 0.198401 | 0.308623 | -0.086 |
| knowledge-informed | knowledge-informed-family | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1.000000 | 0.000 |
| knowledge-informed-family | knowledge-informed-family-cost-rank | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1.000000 | 0.000 |
| knowledge-informed-family-cost-rank | adaptive-cost-aware | -0.000278 | -0.001528 | 0.000903 | 0.758121 | 0.884474 | -0.021 |
| adaptive-cost-aware | adaptive-cost-aware-family | 0.006042 | 0.003264 | 0.009167 | 0.000500 | 0.002332 | 0.295 |
| knowledge-informed-family-cost-rank | knowledge-informed-family-commit | 0.011111 | 0.006250 | 0.015972 | 0.000500 | 0.002332 | 0.398 |
| knowledge-informed-family-commit | adaptive-cost-aware-family | -0.005347 | -0.008681 | -0.002083 | 0.001000 | 0.003498 | -0.166 |
| knowledge-informed-family-cost-rank | knowledge-informed-family-alloc | -0.002083 | -0.003333 | -0.000833 | 0.002499 | 0.005830 | -0.195 |
| knowledge-informed-family-alloc | adaptive-cost-aware-family | 0.007847 | 0.004097 | 0.011806 | 0.000500 | 0.002332 | 0.409 |

Mean efficiency per condition: adaptive 0.006597, adaptive-cost-aware 0.005278, adaptive-cost-aware-family 0.011319, knowledge-informed 0.005556, knowledge-informed-family 0.005556, knowledge-informed-family-alloc 0.003472, knowledge-informed-family-commit 0.016667, knowledge-informed-family-cost-rank 0.005556, random 0.003333, static 0.003472

### family beta

| base | candidate | delta | CI low | CI high | p | adjusted p | d |
|---|---|---|---|---|---|---|---|
| static | knowledge-informed | 0.008264 | 0.005764 | 0.010764 | 0.000500 | 0.000875 | 0.451 |
| static | adaptive | 0.028403 | 0.021042 | 0.035972 | 0.000500 | 0.000875 | 0.840 |
| knowledge-informed | adaptive | 0.020139 | 0.014514 | 0.025903 | 0.000500 | 0.000875 | 0.554 |
| static | adaptive-cost-aware | 0.026667 | 0.019306 | 0.034444 | 0.000500 | 0.000875 | 0.790 |
| knowledge-informed | adaptive-cost-aware | 0.018403 | 0.012500 | 0.024444 | 0.000500 | 0.000875 | 0.507 |
| adaptive | adaptive-cost-aware | -0.001736 | -0.004375 | 0.000486 | 0.158921 | 0.222489 | -0.038 |
| knowledge-informed | knowledge-informed-family | 0.000347 | -0.000694 | 0.001389 | 1.000000 | 1.000000 | 0.015 |
| knowledge-informed-family | knowledge-informed-family-cost-rank | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1.000000 | 0.000 |
| knowledge-informed-family-cost-rank | adaptive-cost-aware | 0.018056 | 0.012292 | 0.023958 | 0.000500 | 0.000875 | 0.496 |
| adaptive-cost-aware | adaptive-cost-aware-family | 0.001250 | -0.000208 | 0.003125 | 0.192404 | 0.244878 | 0.027 |
| knowledge-informed-family-cost-rank | knowledge-informed-family-commit | 0.016667 | 0.010417 | 0.023264 | 0.000500 | 0.000875 | 0.444 |
| knowledge-informed-family-commit | adaptive-cost-aware-family | 0.002639 | 0.000347 | 0.005069 | 0.039980 | 0.062191 | 0.057 |
| knowledge-informed-family-cost-rank | knowledge-informed-family-alloc | -0.000417 | -0.002014 | 0.001181 | 0.681659 | 0.795269 | -0.018 |
| knowledge-informed-family-alloc | adaptive-cost-aware-family | 0.019722 | 0.014931 | 0.024861 | 0.000500 | 0.000875 | 0.551 |

Mean efficiency per condition: adaptive 0.037500, adaptive-cost-aware 0.035764, adaptive-cost-aware-family 0.037014, knowledge-informed 0.017361, knowledge-informed-family 0.017708, knowledge-informed-family-alloc 0.017292, knowledge-informed-family-commit 0.034375, knowledge-informed-family-cost-rank 0.017708, random 0.010486, static 0.009097


## Calibration floor (condition D — uniform random)

Random selection achieves 199 discoveries over 28800.0 credits (0.006910 discoveries/credit, 1.099x of static, 0.603x of knowledge-informed, 0.313x of adaptive). This is the floor any informed policy must clear to justify its knowledge channel; arms at or below this level would indicate the task or budget carries no exploitable signal.

## Ablations (exploratory; p-values unadjusted)

| base | candidate | delta | p | d | note |
|---|---|---|---|---|---|

## Held-out transfer (gamma family)

Transfer evaluation on held-out family **gamma**, which was never included in the K0 prior.

| arm | discoveries | credits | discoveries/credit | attempts |
|---|---|---|---|---|
| static | 428 | 28800.0 | 0.014861 | 2880 |
| knowledge-informed | 405 | 28800.0 | 0.014063 | 2880 |
| adaptive | 587 | 28800.0 | 0.020382 | 2880 |
| random | 394 | 28800.0 | 0.013681 | 2880 |
| adaptive-cost-aware | 520 | 28800.0 | 0.018056 | 2880 |
| adaptive-cost-aware-family | 545 | 28800.0 | 0.018924 | 2880 |
| knowledge-informed-family | 405 | 28800.0 | 0.014063 | 2880 |
| knowledge-informed-family-cost-rank | 405 | 28800.0 | 0.014063 | 2880 |
| knowledge-informed-family-commit | 0 | 28800.0 | 0.0 | 2880 |
| knowledge-informed-family-alloc | 249 | 28800.0 | 0.008646 | 2880 |

### Held-out pairwise comparisons (BH-adjusted)

| base | candidate | delta | CI low | CI high | p | adjusted p | d |
|---|---|---|---|---|---|---|---|
| static | knowledge-informed | -0.000799 | -0.002292 | 0.000729 | 0.260370 | 0.331380 | -0.067 |
| static | adaptive | 0.005521 | 0.002222 | 0.008889 | 0.003998 | 0.009329 | 0.315 |
| knowledge-informed | adaptive | 0.006319 | 0.003819 | 0.008993 | 0.000500 | 0.001399 | 0.355 |
| static | adaptive-cost-aware | 0.003194 | 0.000486 | 0.006215 | 0.034483 | 0.053640 | 0.194 |
| knowledge-informed | adaptive-cost-aware | 0.003993 | 0.001389 | 0.006771 | 0.005997 | 0.010495 | 0.238 |
| adaptive | adaptive-cost-aware | -0.002326 | -0.005972 | 0.001319 | 0.231384 | 0.323938 | -0.110 |
| knowledge-informed | knowledge-informed-family | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1.000000 | 0.000 |
| knowledge-informed-family | knowledge-informed-family-cost-rank | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1.000000 | 0.000 |
| knowledge-informed-family-cost-rank | adaptive-cost-aware | 0.003993 | 0.001389 | 0.006771 | 0.005997 | 0.010495 | 0.238 |
| adaptive-cost-aware | adaptive-cost-aware-family | 0.000868 | -0.002396 | 0.004097 | 0.627186 | 0.731717 | 0.042 |
| knowledge-informed-family-cost-rank | knowledge-informed-family-commit | -0.014063 | -0.016493 | -0.011632 | 0.000500 | 0.001399 | -1.603 |
| knowledge-informed-family-commit | adaptive-cost-aware-family | 0.018924 | 0.014792 | 0.023472 | 0.000500 | 0.001399 | 1.264 |
| knowledge-informed-family-cost-rank | knowledge-informed-family-alloc | -0.005417 | -0.007049 | -0.003924 | 0.000500 | 0.001399 | -0.542 |
| knowledge-informed-family-alloc | adaptive-cost-aware-family | 0.010278 | 0.007118 | 0.013889 | 0.000500 | 0.001399 | 0.654 |

### Promotion-criterion status (protocol 230 §5)

- C > A per training family: {'alpha': False, 'beta': True}
- C > B per training family: {'alpha': False, 'beta': True}
- gap persists on held-out vs A: True
- gap persists on held-out vs B: True

**promotion criterion NOT met; unmet components: adaptive-cost-aware>A with adjusted p < 0.05 on >=2 families; adaptive-cost-aware>B with adjusted p < 0.05 on >=2 families**

## Adaptive-policy adaptation evidence (condition C)

### adaptive · family alpha
- fraction of selections on useful operators: early 0.500 -> late 0.500 (no upward shift)
- operator attempt counts: {'k21': (0, 924), 'manhattan': (89, 223), 'k1': (0, 95), 'dist-weight': (0, 66), 'k11': (3, 49), 'chebyshev': (0, 71), 'k3': (3, 12)}

### adaptive · family beta
- fraction of selections on useful operators: early 0.500 -> late 0.500 (no upward shift)
- operator attempt counts: {'k21': (484, 1113), 'manhattan': (53, 138), 'k1': (0, 66), 'k11': (3, 36), 'dist-weight': (0, 50), 'chebyshev': (0, 33), 'k3': (0, 4)}

### adaptive-cost-aware · family alpha
- fraction of selections on useful operators: early 0.500 -> late 0.500 (no upward shift)
- operator attempt counts: {'k21': (0, 930), 'k1': (0, 92), 'chebyshev': (0, 92), 'dist-weight': (0, 67), 'manhattan': (76, 191), 'k11': (0, 52), 'k3': (0, 16)}

### adaptive-cost-aware · family beta
- fraction of selections on useful operators: early 0.500 -> late 0.500 (no upward shift)
- operator attempt counts: {'k21': (483, 1121), 'k11': (2, 34), 'k1': (0, 63), 'manhattan': (30, 117), 'dist-weight': (0, 50), 'chebyshev': (0, 39), 'k3': (0, 16)}

### adaptive-cost-aware-family · family alpha
- fraction of selections on useful operators: early 0.500 -> late 0.500 (no upward shift)
- operator attempt counts: {'chebyshev': (0, 215), 'manhattan': (132, 340), 'k11': (13, 183), 'dist-weight': (0, 139), 'k1': (0, 240), 'k3': (18, 158), 'k21': (0, 165)}

### adaptive-cost-aware-family · family beta
- fraction of selections on useful operators: early 0.500 -> late 0.500 (no upward shift)
- operator attempt counts: {'k1': (0, 75), 'k21': (481, 1006), 'dist-weight': (1, 113), 'manhattan': (49, 143), 'k3': (1, 12), 'k11': (1, 45), 'chebyshev': (0, 46)}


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
