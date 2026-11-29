# Inverting Varian: Five Room Checks That Catch Model Misspecification Before Code

Replication materials for ["Inverting Varian: Five Room Checks That Catch Model Misspecification Before Code"](https://tooearlytosay.com/research/methodology/varian-room-modeling/).

## What it shows

Hal Varian's 1997 essay, *How to Build an Economic Model in Your Spare Time*, recommends testing ideas early with non-economists. This package provides the reproducible numerical mechanics (`SOFTWARE_TEST_MONTE_CARLO`), upstream cross-study provenance reconciliations, figure generator, and open zero-macro Excel workbook for five room checks run before locking an econometric specification:

1. **Three-Color Parameter Card (Operating Regimes):** Reconciles pooled vs. period-stratified county public-health spending-to-mortality slopes (`-0.024` pooled across `1,163` county-years vs. `-0.238` in the `2003–2019` pre-pandemic crosswalk excluding debt service and `+0.247` in the `2020–2023` emergency-grant era).
2. **One-Page Stage Funnel (Intermediate Bottleneck):** Reconciles the flat two-way fixed-effects slope (`-0.007`, `p = 0.981` across `51` units and `443` state-years) with the `50`-unit three-stage log-variance decomposition (`24.6%` intake, `75.4%` investigative triage, `0.0%` adjudication for all-enforcement; `19.0%`, `84.2%`, `-3.2%` for fraud-only).
3. **Four-Line Additive Wedge Table (Relevant Population):** Reconciles the unconditional population interaction (`-6.44` utility units) against the conditional buyer interaction (`+2.55` in the four-choice model; `+2.77`, `MCSE = 0.16` in the eleven-choice market, with `74.8%` to `75.6%` positive net joint value).
4. **Concept-Equivalence Coding Sheet (Synonym Grouping):** Reconciles literal all-terms macro recall (`50.8%` single-pass to `61.9%` four-pass, `+11.1 pp`; micro recall `49.7%` to `60.0%` two-family mean, `53.3%` to `64.4%` Claude-only) against concept-equivalence macro recall (`99.0%` single-pass to `99.2%` four-pass, `+0.2 pp`; `100.0%` Claude, `97.9%` Codex) across `45` planted mutations in `15` flawed packets plus `3` clean controls.
5. **Fixed-Token Budget Board (`SOFTWARE_TEST_MONTE_CARLO`, `seed = 20261128`):** Simulates `2,000` rooms of `24` practitioners evaluating `5` options (`utilities = 3.20, 2.50, 1.90, 1.40, 1.10`, perception noise `SD = 0.55`, desirability offset `3.0`). Unconstrained `1–5` Likert top-2-box approval bunches between `86.2%` (`0.8624`) and `100.0%`, uniquely recovering the top-two set in `8.5%` of rooms, whereas a distinct 2-token budget (`48` tokens/room) yields mean shares of `48.5%, 37.3% (0.3728), 10.8% (0.1076), 2.6%, 0.9%` and recovers the top-two set in `99.65%` of rooms (mean ratings recover `97.8%` at offset `3.0`, `99.95%` at offset `2.0`, and `8.5%` at offset `4.0`). A second simulation (`seed = 20261129`, utilities `7.0, 1.0, 0.8, 0.7, 0.5`) illustrates the hard cardinal-truncation limit (`50.0%` token cap vs. `70.0%` cardinal share, a `20.0 pp` gap).

## Files

| File | What it is |
|------|------------|
| `code/verify_workshop_mechanics.py` | Recomputes the seeded Monte Carlo elicitation simulations (`20261128`, `20261129`), verifies upstream study hashes and numbers, and writes `data/results.json`. |
| `code/build_workshop_template.py` | Generates and verifies the zero-macro 3-tab Excel workbook `data/varian_room_workshop_template.xlsx` with live comparative-statics `=CONCATENATE(...)` formulas. |
| `code/generate_figures.py` | Generates the 6 single-panel figures (`1476x828 px`, `.png` and `.webp`) from `data/results.json` and enforces `figure_overlap_check.py`. |
| `data/results.json` | Frozen machine-readable simulation outputs, upstream study provenance hashes, and `plotted` figure bindings. |
| `data/varian_room_workshop_template.xlsx` | Downloadable 3-tab Excel template (`1_Parameter_Audit_Cards`, `2_Four_Line_Wedge_Table`, `3_Live_Comparative_Statics`). |
| `figures/*.webp` | Single-panel WebP figures rendered for the published article. |

## Run

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python code/verify_workshop_mechanics.py
python code/build_workshop_template.py
python code/generate_figures.py
```
