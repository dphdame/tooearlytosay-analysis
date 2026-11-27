# California Paid Family Leave at 12 Weeks: Gross Fund Outlays, Employer Crowd-Out, and Wage-Tier Incidence

Reproducible analysis and figure-generation package for the *Too Early To Say* article [**California Paid Family Leave at 12 Weeks: Gross Fund Outlays, Employer Crowd-Out, and Wage-Tier Incidence**](https://tooearlytosay.com/research/health-policy/pfl-expansion-gross-vs-net-incidence/).

## Overview

This repository unbundles the fiscal and distributional mechanics of extending California Paid Family Leave (PFL) from 8 to 12 weeks across 18.5 million State Disability Insurance (SDI) covered workers ($1,371.5 billion in 2026 state-plan taxable wages):

- **Gross SDI Fund Outlays vs. Net Household Transfers (2026 & 2025–2030):**
  - **Floor Scenario (`25%` take-up, `5%` extensive margin, `50%` crowd-out):** `$417.8M` gross SDI outlays (`$403.7M` statutory benefits + `$14.1M` admin) vs. `$201.8M` net household transfers (`$201.9M` employer crowd-out offset); exact self-financed SDI rate of `1.33046%` (`+0.03046 pp`, `+$30.46/yr` per `$100k` wages; `1.330%` / `+0.030 pp` on a three-decimal statutory schedule, raising `$411.5M`); 6-year cumulative totals of `$2.688B` gross outlays and `$1.298B` net transfers.
  - **Expected Scenario (`35%` take-up, `12%` extensive margin, `30%` crowd-out):** `$623.9M` gross SDI outlays (`$602.8M` statutory benefits + `$21.1M` admin) vs. `$422.0M` net household transfers (`$180.8M` employer crowd-out offset); exact self-financed SDI rate of `1.34549%` (`+0.04549 pp`, `+$45.49/yr` or `$3.79/mo` per `$100k` wages; `1.345%` / `+0.045 pp` on a three-decimal statutory schedule, raising `$617.2M` with `$6.7M` drawn from SDI reserves); 6-year cumulative totals of `$4.013B` gross outlays and `$2.714B` net transfers.
  - **Ceiling Scenario (`100%` take-up, `20%` extensive margin, `0%` crowd-out):** `$1,910.0M` gross SDI outlays (`$1,845.4M` statutory benefits + `$64.6M` admin) vs. `$1,845.4M` net household transfers; exact self-financed SDI rate of `1.43926%` (`+0.13926 pp`, `+$139.26/yr` per `$100k` wages; `1.439%` / `+0.139 pp` display rate, raising `$1,906.4M`); 6-year cumulative totals of `$12.286B` gross outlays and `$11.870B` net transfers, overstating Expected gross outlays by **`3.06x`**.
- **Multi-Year Solvency (2025–2030 at Unadjusted `1.300%` Rate):**
  - Under the Expected scenario, the year-end SDI reserve dips to `$1.96B` (`10.8%`) in 2026 before rebuilding along the post-2024 uncapped wage slope to `$6.37B` (`30.4%`) by 2030, exceeding the EDD `25%` (`$5.07B`) reserve adequacy floor. Under the Ceiling scenario, the fund becomes insolvent in 2026 (`-$0.58B`, `-3.0%`) and reaches `-$1.70B` (`-7.6%`) by 2030.
- **Illustrative Distributional Incidence Across Stylized Wage Groups (SB 951 Rules):**
  - Because public EDD claim records are not linked to individual worker wages, `05_equity_analysis.py` models five stylized wage groups (`Q1`–`Q5`) using 2023 ACS brackets, stylized worker shares (`25%`, `22%`, `20%`, `18%`, `15%`), stylized group mean wages (`$18k`, `$35k`, `$57k`, `$88k`, `$165k`), baseline usage shares (`14%`, `18%`, `22%`, `24%`, `22%`), and expansion usage-boost multipliers (`1.20`, `1.15`, `1.10`, `1.05`, `1.00`).
  - Across all five groups, exact self-financed payroll taxes (`+0.04549 pp`) sum to `$623.9M` (and display-rate taxes at `+0.04500 pp` sum to `$617.2M`), gross statutory benefits sum to `$602.8M`, net benefit transfers (gross benefits minus exact self-financed taxes) sum to `-$21.1M` (exact 3.5% EDD administrative overhead), and net household transfers after crowd-out sum to `$422.0M`.
  - Bottom two stylized wage groups (`Q1` and `Q2`, earning up to `$45,000`) contribute `19.0%` of uncapped SDI payroll taxes (`$43.7M` + `$74.8M` = `$118.5M` exact; `$43.3M` + `$74.0M` = `$117.3M` at display rate) and receive `34.4%` of stylized expansion benefits (`$93.0M` + `$114.6M` = `$207.6M` in gross statutory benefits; `$65.1M` + `$80.2M` = `$145.3M` after crowd-out), yielding an illustrative **`+$89.1M` net statutory benefit transfer** (`+$49.3M` in `Q1`, `+$39.8M` in `Q2`) and **`+$26.8M` after employer crowd-out** (illustrative progressivity index = `+0.095`).

## Directory Structure

```text
pfl-expansion-incidence/
├── README.md
├── requirements.txt
├── code/
│   ├── 01_build_pfl_incidence_and_figures.py
│   └── pfl_model/                     # Self-contained SDI/PFL simulation modules
├── data/
│   ├── README.md
│   ├── raw/                           # EDD May 2026 forecast manifest & 2023 ACS B20001 table
│   └── processed/
│       ├── scenario_summary_2026_2030.csv
│       ├── annual_trajectories_2025_2030.csv
│       ├── quintile_incidence_2026.csv
│       ├── parameter_sensitivity_2026.csv
│       └── peer_state_comparison_2026.csv
└── figures/
    ├── fig1_gross_outlays_vs_net_transfers_and_solvency.webp
    └── fig2_quintile_incidence_and_tornado.webp
```

## Reproducing the Analysis and Figures

```bash
python3 code/01_build_pfl_incidence_and_figures.py
```

The script loads the bundled simulation modules in `code/pfl_model/` and raw parameters in `data/raw/`, enforces fail-closed `ValueError` accounting gates before writing any outputs, exports all five CSV tables to `data/processed/`, and renders both WebP publication figures in `figures/`.
