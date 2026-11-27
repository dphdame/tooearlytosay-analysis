# When Crisis Spending Breaks Panel Models: California County Public Health Spending and Mortality (2003–2023)

Replication data, Frisch-Waugh-Lovell decomposition, distributed-lag and long-difference tables, and figure-generation scripts for the *Too Early To Say* article:
**[When Crisis Spending Breaks Panel Models: Public Health Regimes in California](https://tooearlytosay.com/research/health-policy/public-health-spending-regime-shifts/)**

## Summary of Findings

- **Pre-COVID Protective Regime vs. COVID-Era Emergency Grant Inversion:** Across 57 California counties (excluding City and County of San Francisco's consolidated municipal-hospital budget; $N = 1,163$ county-years over FY 2003–2023), within-county increases in State Controller's Office (SCO) public health spending per capita are negatively associated with all-cause mortality during the pre-pandemic 2003–2016 single-regime window ($\hat{\beta} = -0.264$ deaths per 100,000 per \$1/capita, $\text{SE} = 0.116, p = 0.023$) and the harmonized 2003–2019 pre-COVID crosswalk window ($\hat{\beta} = -0.238, \text{SE} = 0.078, p = 0.002$).
- **Frisch-Waugh-Lovell Variance Dominance ($60.8\%$ COVID Weight in 4 Years):** During 2020–2023 ($N = 220$), emergency federal/state COVID-19 grants tripled spending dispersion (within-county residual variance share $w_{\text{COVID}} = 60.83\%$ vs. $w_{\text{pre}} = 39.17\%$ across the preceding 17 years) while arriving alongside pandemic mortality surges ($\hat{\beta}_{\text{COVID}} = +0.247, p = 0.001$), collapsing the unstratified 21-year pooled TWFE slope to an apparent null ($\hat{\beta}_{\text{pooled}} = -0.024, p = 0.413$).
- **Horizon & Lag Sensitivity:** Temporally separated long-differences, distributed lags ($0, 1, 2, 3, 5, 8$ years), and $k = 1\dots 16$ year first-difference horizons do not survive Benjamini-Hochberg / Holm multiplicity adjustments ($q < 0.05$).

## Directory Structure

- `data/raw/analysis_panel_subset_verified.csv`: Verified 57-county California SCO (`uctr-c2j8`) + CDPH residence mortality + Census/BLS control panel (FY 2003–2023, $N = 1,163$).
- `data/*.csv`: Exported regression, FWL decomposition, SCO FY 2017 accounting crosswalk validation, distributed-lag, and multi-horizon long-difference tables.
- `code/01_verify_regime_and_horizon_estimates.py`: Recomputes the within-regime TWFE slopes, county-clustered SEs, and exact FWL variance decomposition from `data/raw/analysis_panel_subset_verified.csv`.
- `code/02_generate_figures.py`: Generates `figures/fig1_regime_inversion_forest.webp` and `figures/fig2_long_diff_lag_horizon.webp` (plus `.svg` vectors).

## Reproduction

```bash
pip install -r requirements.txt
python3 code/01_verify_regime_and_horizon_estimates.py
python3 code/02_generate_figures.py
```
