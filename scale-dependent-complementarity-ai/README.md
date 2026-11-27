# Scale-Dependent Complementarity in AI Subscriptions: Selection Integrals, Derivative Decompositions, and Encompassing Demand Simulations

Replication code, frozen numerical outputs, and figure-generation scripts for the *Too Early To Say* article:
**[When Substitutes Become Complements: Scale-Dependent Demand in AI Subscriptions](https://tooearlytosay.com/research/methodology/scale-dependent-complementarity-ai/)**

## Contents

- `code/verify_scale_complementarity.py`: Reproduces the published-parameter four-choice and eleven-choice bundle selection integrals, eight-quarter cross-price elasticity decompositions, and scale-dependent crossover demand simulations.
- `code/verify_encompassing_robustness.py`: Standalone Gauss-Hermite quadrature node-ladder, multi-start, local profile log-likelihood curvature, and primary-capacity shock robustness suite.
- `code/verify_decline_high_precision.py`: High-precision (4,000,000-draw) Monte Carlo integration check for 2024Q2–2026Q1 decline comparisons, verifying SHA-256 provenance against the locked harnesses.
- `code/article_contribution_split.py`, `code/article_snippet_1.py`, `code/article_snippet_2.py`: Standalone scripts for the inline decompositions and code blocks in the article.
- `code/generate_figures.py`: Generates all nine publication exhibits (`figure0`–`figure8` in `.webp` and `.svg`) with programmatic zero-overlap checks (`code/figure_overlap_check.py`) and JSON pointer provenance (`figures/figure_data.json`).
- `data/`: Transcribed parameter inputs and locked simulation/integration outputs (`results.json`, `results_robustness.json`, `results_decline_high_precision.json`, `corpus_census_frozen.json`).

## Reproduction

```bash
pip install -r requirements.txt
python3 -B code/article_snippet_1.py
python3 -B code/article_snippet_2.py
python3 -B code/article_contribution_split.py
python3 -B code/generate_figures.py
```
