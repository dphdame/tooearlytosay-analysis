# Validate Double Machine Learning

Replication materials for ["Validating a Double Machine Learning Estimate"](https://tooearlytosay.com/research/methodology/validate-double-ml/)

## Overview

Double machine learning (DML) folds a flexible machine-learning model into a causal estimator: it lets
the model estimate nonlinear nuisance functions while still permitting root-n inference for the
treatment effect under its regularity and nuisance-rate conditions. A **naive** way to do this,
plugging a regularized ML estimate of `g(X)` directly into a non-orthogonal score even with sample
splitting, runs cleanly and returns an **attenuated** effect. This project ships the check that
catches it: plant a **known** treatment effect in simulated data and test whether each implementation
recovers it. The `verify_estimator` helper is the same drop-in tool from the companion project
([validate-ai-econometric-code](../validate-ai-econometric-code/)); here it is pointed at DML.

## What it demonstrates

Against a planted true effect of **1.0** in a partially linear model (`n = 2,000`, `p = 20` standard
normal controls, `GradientBoostingRegressor(random_state=0)`) whose treatment is negatively confounded
with the outcome through shared nonlinear functions of `X`:

1. **The catch (pure ML regularization bias in a non-orthogonal score).** On the reference seed
   (`20260701`), the sample-split non-orthogonal ML plug-in recovers **0.781** (bias `-0.219`) while
   5-fold cross-fitted DML recovers **0.971**, nominal 95% CI `[0.926, 1.016]`. Across 50 independent
   draws, the naive plug-in averages **0.784** (MC SE `0.006`, bias `-0.216`, **FAIL**) while
   cross-fitted DML averages **0.943** (MC SE `0.004`, bias `-0.057`, **PASS**). Evaluating the exact
   same non-orthogonal plug-in moment at the true oracle `g0(X)` averages **1.002** (MC SE `0.003`,
   **PASS**), confirming zero algebraic inconsistency and proving that the naive plug-in's failure is
   pure ML regularization bias even with sample splitting.
2. **The limit: close, not exact.** Across 50 draws, DML recovers `0.943` rather than `1.000`. This
   package establishes that the mean is within the pre-specified `0.10` engineering tolerance. It does
   not identify the remaining `-0.057` difference as finite-sample noise or demonstrate that it shrinks
   with sample size; those claims would require a sample-size and coverage study.
3. **The limit that matters: only a planted omission can be caught.** On the included negative-control
   DGP, a hidden standard-normal confounder `U` raises both `D` and `Y` with coefficient `+1.0` and is
   withheld from `X`. DML averages **1.440** (MC SE `0.003`, bias `+0.440`, **FAIL**) and the runner
   requires this case to fail. The check catches the omission only because the DGP explicitly generates
   it. A validation DGP that never generates the missing `U` cannot establish that a real control set
   is complete.

## How to Run

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cd code
python verify_double_ml.py
```

The run prints the single reference draw, the 50-draw oracle/naive/DML planted-truth check (with
PASS/FAIL against the planted effect), and the omitted-confounder limit, and writes `data/results.json`.
The expected release-gate pattern is oracle **PASS**, naive **FAIL**, cross-fitted DML **PASS**, and
omitted-confounder **FAIL**; the runner exits nonzero if any status flips. All numbers are reproducible
from fixed seeds; no data download is required.

## Files

| File | What it is |
|------|------------|
| `code/verify_estimator.py` | The generic drop-in `verify_estimator(estimator, simulate_dgp, true_effect, tol)` helper (shared with the companion project). |
| `code/dml_plm.py` | The estimators under test: `oracle_plugin`, sample-split `naive_plugin`, and 5-fold cross-fitted `dml_plm` / `dml_plm_se`, plus the two data-generating processes. |
| `code/verify_double_ml.py` | The proof: runs the oracle moment check, the naive-vs-DML check (the catch), and the omitted-confounder check (the limit), and writes `data/results.json`. |
| `code/make_dml_figure.py` | Renders the article's `results.webp` dot plot and sidecar `results.json` from `data/results.json`. |
| `data/results.json` | Frozen 50-draw Monte Carlo means and MC SEs emitted by `verify_double_ml.py`. |

## References

- Chernozhukov, V., Chetverikov, D., Demirer, M., Duflo, E., Hansen, C., Newey, W., & Robins, J. (2018).
  Double/debiased machine learning for treatment and structural parameters. *The Econometrics Journal*,
  21(1), C1-C68. https://doi.org/10.1111/ectj.12097
- Robinson, P. M. (1988). Root-N-consistent semiparametric regression. *Econometrica*, 56(4), 931-954.
  https://doi.org/10.2307/1912705
