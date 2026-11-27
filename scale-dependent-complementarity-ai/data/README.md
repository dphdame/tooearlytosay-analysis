# Frozen sources and Phase D displays

Date: 2026-11-01. Run `python3 -B code/generate_figures.py` from the analysis project.
The generator reads `data/results.json` and `data/results_robustness.json` directly;
it never runs the verification harnesses or estimates new results. Source SHA-256
fingerprints, exact JSON pointers, signed observations and derived profile losses
are retained in `figures/figure_data.json`.

Four-choice headlines use `nber_table3_authentic.quotable`. Eleven-choice results
use `method_B` and its MCSE, with only the 2024Q2/2024Q3 elasticities and their MCSE
drawn from `method_B_high_precision`. Error bars are ±1.96 integration MCSE at fixed
printed parameters; they are not parameter sampling intervals. Share axes show
percentages without changing the underlying fractions. Derivatives are displayed
in units of 10,000 times the raw derivative. GH28 is excluded from these figures.

Figure 3 reads the standalone robustness audit, whose content is checked against
the embedded audit. The complete node ladder, all three starts on every reference,
best-objective SDs, and Q13/Q81 fixed-SD profiles are preserved. Each profile loss
is its own model/panel/order maximum best grid log likelihood minus the local
fit log likelihood. The near-zero region uses a symmetric-log horizontal scale;
connecting lines supply no fitted information. Capacity curves use the saved
assumed utility scenarios and latent top-decile B-adoption changes from baseline.
The figure is SOFTWARE_TEST / Monte Carlo, with no estimator-validation claim.

Render parameters: DejaVu Sans, 140 dpi PNG, Pillow WebP quality 78/method 6,
fixed palette, no stochastic drawing. The overlap checker runs before every save.
The script copies PNG/WebP/SVG into the authorized site directories, checks
the frozen site numeric sidecar and writes local alt-text data. Alt values use four significant
figures with trailing zeros retained and exponents expanded into decimal notation.
Sidecar scalars and plotted values are full-precision magnitudes. Each plotted
entry retains its full-precision signed_value; negative labels explicitly say
"(negative) magnitude". The provenance gate compares magnitudes only, so signs
are bound by that label and signed_value. Figures and figure_data.json retain
signed values; derived profile losses retain their operands and transform.

The additive post-Gate-3 calculation in `data/results_decline_high_precision.json`
comes from `python3 -B code/verify_decline_high_precision.py`. It imports the frozen
harness probability function and parameters, first reproduces comparisons 3 and 4
of `paper_reproduction_checks` (values and paired integration MCSEs exactly), then
uses the same seed and definitions for a fixed 4,000,000 draws in 200,000-draw
chunks. The new JSON retains both blocks, their MCSEs, computed gaps to the paper's
target, definitions, scope and SHA-256 fingerprints of both original harnesses and
both original results files. `data/results.json`, `data/results_robustness.json`
and the two original harnesses are unchanged. This adds integration precision only;
it grants no new parameter inference or scientific acceptance. The builder reads
all displayed decline values, MCSEs and point gaps from the additive JSON by key.

`code/article_snippet_1.py` and `code/article_snippet_2.py` are the article's code
blocks. `code/article_contribution_split.py` is additive: it reads the locked results
and re-integrates the four-choice model at printed parameters to produce the
per-adopter elasticity split and the one-input-at-a-time comparison in the article.
It writes no results file and estimates nothing.
