# From Polite Consensus to Useful Disagreement: Testing Economic Model Assumptions With Practitioners

Summary-and-figure reproduction materials (`SUMMARY_AND_FIGURE_REPRODUCTION`) for ["From Polite Consensus to Useful Disagreement: Testing Economic Model Assumptions With Practitioners"](https://tooearlytosay.com/research/methodology/varian-room-modeling/).

## Scope and Provenance

This directory is a **summary-and-figure reproduction package** (`SUMMARY_AND_FIGURE_REPRODUCTION`). Rather than re-estimating the underlying panel regressions, demand integrations, or 504 sandboxed benchmark calls from raw primary data (which live in their respective upstream study packages), this package bundles the four upstream summary artifacts in `data/upstream/`, verifies each file against its immutable upstream study identifier, expected SHA-256 digest, and expected byte count in `data/upstream/UPSTREAM_MANIFEST.json` (and cross-checks sibling study directories when present in a full repository checkout), writes `data/results.json`, and regenerates the six article figures.

Hal Varian's 1997 essay, *How to Build an Economic Model in Your Spare Time*, recommends testing ideas early with non-economists, while Priya Parker's *The Art of Gathering* (2018) explains why unstructured meetings default to polite harmony or scattered talk unless bounded by generous authority and good controversy. The five pre-estimation checks separate **public-study empirical/model summaries** (Checks 1–3) from **`SOFTWARE_TEST` software demonstrations** (Checks 4–5):

1. **Operating-Regime Boundary Check (`PUBLIC_STUDY_SUMMARY_ARTIFACT`, `tooearlytosay:public-health-spending-regime-shifts:2026-10-27`, SHA-256 `27c428f0...`):** Reconciles pooled vs. period-stratified county public-health spending-to-mortality slopes (`-0.024` pooled across `1,163` county-years vs. `-0.238` in the `2003–2019` pre-pandemic crosswalk excluding debt service and `+0.247` in the `2020–2023` emergency-grant era).
2. **Stage-Ratio Decomposition Check (`PUBLIC_STUDY_SUMMARY_ARTIFACT`, `tooearlytosay:medicaid-managed-care-fraud-triage:2026-11-15`, SHA-256 `ac274762...`):** Reconciles the flat two-way fixed-effects slope (`-0.007`, `p = 0.981` across `51` units and `443` state-years) with the `50`-unit three-stage log-variance decomposition (`24.6%` intake, `75.4%` investigative triage, `0.0%` adjudication for all-enforcement; `19.0%`, `84.2%`, `-3.2%` for fraud-only).
3. **Population-to-Participant Wedge Check (`PUBLIC_STUDY_SUMMARY_ARTIFACT`, `tooearlytosay:scale-dependent-complementarity-ai:2026-11-01`, SHA-256 `4be5c4a3...`):** Reconciles the unconditional population interaction (`-6.44` utility units) against the conditional buyer interaction (`+2.55` in the four-choice model; `+2.77`, `MCSE = 0.16` in the eleven-choice market, with `74.8%` to `75.6%` positive net joint value).
4. **Concept-Equivalence Rule Check (`SOFTWARE_TEST` software demonstration, `tooearlytosay:token-scaling-econometric-audit:2026-11-01:SOFTWARE_TEST`, SHA-256 `b1d45427...`):** Software-scoring demonstration on `45` deliberately planted code-and-table mutations across `15` scripted evaluation packets plus `3` clean controls (not empirical practitioner workshop data). Reconciles literal all-terms macro recall (`50.8%` single-pass to `61.9%` four-pass, `+11.1 pp`; micro recall `49.7%` to `60.0%` two-family mean, `53.3%` to `64.4%` Claude-only) against concept-equivalence macro recall (`99.0%` single-pass to `99.2%` four-pass, `+0.2 pp`; `100.0%` Claude, `97.9%` Codex).
5. **Fixed-Budget & Over-Inclusion Cost Check (`SOFTWARE_TEST` software demonstration, `tooearlytosay:token-scaling-econometric-audit:2026-11-01:SOFTWARE_TEST`, SHA-256 `b1d45427...`):** Software-mechanics demonstration on the same `15` scripted packets (`45` planted mutations; not empirical practitioner workshop data). Reconciles zero-penalty evaluation (`w = 0.00` in net audit value `V = TP - w * FA`, where four of five verified four-slice setups tie at `2.867` true positives per scripted packet, or `43/15`, and cross-family sits at `2.800`, or `42/15`) against explicit false-alarm penalties (`w = 1.00` and `w = 2.00`), where delivered false alarms (`0`, `1`, `2`, `4`, and `8` across `15` packets, or `0.000`, `0.067`, `0.133`, `0.267`, and `0.533` per packet) separate net audit value from `2.867` down to `2.333` (`w = 1.00`) and `1.800` (`w = 2.00`), alongside 18-packet full-context verification filtering (`3.56` to `0.44` false alarms, an `87.5%` reduction, and `10.83` to `0.28` surface nitpicks, a `97.4%` reduction).

## Files

| File | What it is |
|------|------------|
| `data/upstream/UPSTREAM_MANIFEST.json` | Immutable manifest pinning upstream study IDs, URLs, expected SHA-256 digests, byte sizes, and evidence classifications (`PUBLIC_STUDY_SUMMARY_ARTIFACT` vs. `SOFTWARE_TEST`). |
| `data/upstream/*` | Tracked upstream summary artifacts verified fail-closed against `UPSTREAM_MANIFEST.json`. |
| `code/verify_workshop_mechanics.py` | Verifies bundled upstream files against pinned SHA-256 digests and byte counts, checks JSON/CSV pointers, and writes `data/results.json`. |
| `code/generate_figures.py` | Generates the 6 single-panel WebP figures (`1476x828 px`) from `data/results.json` and enforces `code/figure_overlap_check.py`. |
| `code/figure_overlap_check.py` | Programmatic bounding-box overlap detector invoked before saving each figure. |
| `code/check_scope_fence.py` | Enforces the scope boundary across code, data, and prose. |
| `data/results.json` | Frozen machine-readable summary outputs, verified SHA-256 provenance records, and `plotted` figure bindings. |
| `figures/*.webp` | Single-panel WebP figures rendered for the published article (`Figures 2` and `6` labeled `SOFTWARE_TEST`). |

## Run (Summary and Figure Reproduction)

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python code/verify_workshop_mechanics.py
python code/generate_figures.py
```
