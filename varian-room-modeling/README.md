# From Polite Consensus to Useful Disagreement: Testing Economic Model Assumptions With Practitioners

Replication materials for ["From Polite Consensus to Useful Disagreement: Testing Economic Model Assumptions With Practitioners"](https://tooearlytosay.com/research/methodology/varian-room-modeling/).

## What it shows

Hal Varian's 1997 essay, *How to Build an Economic Model in Your Spare Time*, recommends testing ideas early with non-economists, while Priya Parker's *The Art of Gathering* (2018) explains why unstructured meetings default to polite harmony or scattered talk unless bounded by generous authority and good controversy. This package provides the tracked upstream study inputs, provenance verifier, and figure generator for five pre-estimation checks run before locking an econometric specification:

1. **Operating-Regime Boundary Check:** Reconciles pooled vs. period-stratified county public-health spending-to-mortality slopes (`-0.024` pooled across `1,163` county-years vs. `-0.238` in the `2003–2019` pre-pandemic crosswalk excluding debt service and `+0.247` in the `2020–2023` emergency-grant era).
2. **Stage-Ratio Decomposition Check:** Reconciles the flat two-way fixed-effects slope (`-0.007`, `p = 0.981` across `51` units and `443` state-years) with the `50`-unit three-stage log-variance decomposition (`24.6%` intake, `75.4%` investigative triage, `0.0%` adjudication for all-enforcement; `19.0%`, `84.2%`, `-3.2%` for fraud-only).
3. **Population-to-Participant Wedge Check:** Reconciles the unconditional population interaction (`-6.44` utility units) against the conditional buyer interaction (`+2.55` in the four-choice model; `+2.77`, `MCSE = 0.16` in the eleven-choice market, with `74.8%` to `75.6%` positive net joint value).
4. **Concept-Equivalence Rule Check:** Reconciles literal all-terms macro recall (`50.8%` single-pass to `61.9%` four-pass, `+11.1 pp`; micro recall `49.7%` to `60.0%` two-family mean, `53.3%` to `64.4%` Claude-only) against concept-equivalence macro recall (`99.0%` single-pass to `99.2%` four-pass, `+0.2 pp`; `100.0%` Claude, `97.9%` Codex) across `45` planted mutations in `15` flawed packets plus `3` clean controls.
5. **Fixed-Budget & Over-Inclusion Cost Check:** Reconciles unconstrained zero-penalty evaluation (`w = 0.00` in net audit value `V = TP - w * FA` across the `15` flawed packets, where four of five verified four-slice setups tie at `2.867` true positives per packet, or `43/15`, and cross-family sits at `2.800`, or `42/15`) against explicit false-alarm costs (`w = 1.00` and `w = 2.00`), where delivered flawed-packet false alarms (`0`, `1`, `2`, `4`, and `8` across `15` packets, or `0.000`, `0.067`, `0.133`, `0.267`, and `0.533` per packet) separate net audit value from `2.867` down to `2.333` (`w = 1.00`) and `1.800` (`w = 2.00`), alongside 18-packet full-context verification filtering (`3.56` to `0.44` false alarms, an `87.5%` reduction, and `10.83` to `0.28` surface nitpicks, a `97.4%` reduction).

## Files

| File | What it is |
|------|------------|
| `data/upstream/*` | Tracked upstream public-study summary inputs verified by SHA-256 and JSON/CSV pointer. |
| `code/verify_workshop_mechanics.py` | Verifies upstream study hashes and numbers from `data/upstream/*` and writes `data/results.json`. |
| `code/generate_figures.py` | Generates the 6 single-panel WebP figures (`1476x828 px`) from `data/results.json` and enforces `code/figure_overlap_check.py`. |
| `code/figure_overlap_check.py` | Programmatic bounding-box overlap detector invoked before saving each figure. |
| `code/check_scope_fence.py` | Enforces the scope boundary across code, data, and prose. |
| `data/results.json` | Frozen machine-readable upstream study provenance hashes and `plotted` figure bindings. |
| `figures/*.webp` | Single-panel WebP figures rendered for the published article. |

## Run

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python code/verify_workshop_mechanics.py
python code/generate_figures.py
```
