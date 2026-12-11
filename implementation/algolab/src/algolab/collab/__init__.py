"""Collaborative iterative strategy optimization (Protocol 245).

Deterministic, CPU-only, no LLMs. Three distinct strategy roles
(Proposer/Critic/Selector) iteratively modify a versioned search strategy
under fixed budgets with held-out evaluation and append-only provenance.
"""
