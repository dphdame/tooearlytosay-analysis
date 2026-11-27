# Data Dictionary & Provenance (`pfl-expansion-incidence/data/`)

All processed tables in `data/processed/` are generated deterministically by `code/01_build_pfl_incidence_and_figures.py` from the bundled California Paid Family Leave (PFL) simulation modules in `code/pfl_model/` and cross-checked via fail-closed `ValueError` validation gates against `data/raw/simulation_manifest.json`.

## Primary Data Sources & Stylized Model Assumptions

1. **California Employment Development Department (EDD) May 2026 Disability Insurance (DI) Fund Forecast & Monthly Data Series:**
   - Covered California state-plan workforce: `18,410,000` (2025 actual) and `18,500,000` (2026 baseline forecast).
   - State-plan taxable wages: `$1,326.2B` (2025 actual) and `$1,371.5B` (2026 baseline forecast).
   - Statutory SDI worker contribution rate: `1.200%` (2025) and `1.300%` (2026).
   - PFL first claims paid: `325,055` (2025 actual) and `330,000` (2026 forecast).
   - PFL Average Weekly Benefit Amount (AWBA): `$1,090.00` (2025) and `$1,165.00` (2026), capped at `$1,681/week` (2025) and `$1,765/week` (2026) under Senate Bill 951 (SB 951).
   - Baseline 8-week PFL benefit expenditure: `$2.441B` (2025) and `$2.690B` (2026); total SDI disbursements: `$15.892B` (2025) and `$17.527B` (2026).
2. **Stylized Five-Group Wage Incidence Parameters (`05_equity_analysis.py` & `utils/constants.py`):**
   - Because individual-level EDD claim records linked to worker earnings are not publicly available, `05_equity_analysis.py` defines five stylized earnings groups anchored to 2023 American Community Survey (ACS) annual wage brackets (`Q1: <$25K`, `Q2: $25K-$45K`, `Q3: $45K-$70K`, `Q4: $70K-$110K`, `Q5: >$110K`).
   - Within-group worker shares (`25%`, `22%`, `20%`, `18%`, `15%`), group mean annual wages (`$18,000`, `$35,000`, `$57,000`, `$88,000`, `$165,000`, yielding a `$64,090` stylized statewide mean wage), baseline PFL usage shares (`14%`, `18%`, `22%`, `24%`, `22%`), and duration-extension usage-boost multipliers (`1.20`, `1.15`, `1.10`, `1.05`, `1.00`) represent explicit stylized model assumptions used to illustrate distributional incidence under SB 951.
3. **Peer State Statutory Schedules (2026):**
   - Washington Paid Family and Medical Leave (`PFML`), Colorado Family and Medical Leave Insurance (`FAMLI`), New York Paid Family Leave (`PFL`), and New Jersey Family Leave Insurance (`FLI`).

## Processed CSV Files (`data/processed/`)

| File | Description | Rows |
| :--- | :--- | ---: |
| `scenario_summary_2026_2030.csv` | Unbundled 2026 annual and 2025–2030 cumulative gross statutory benefits, 3.5% administrative overhead, gross SDI fund outlays, employer crowd-out offsets, net household transfers, and both exact unrounded (`+0.03046 pp`, `+0.04549 pp`, `+0.13926 pp`) and three-decimal display (`+0.030 pp`, `+0.045 pp`, `+0.139 pp`) self-financed SDI contribution rates across Floor, Expected, and Ceiling scenarios. | 3 |
| `annual_trajectories_2025_2030.csv` | Year-by-year (2025–2030) gross outlays, net household benefits, year-end SDI fund balances ($B), and reserve ratios (% of annual disbursements) at the unadjusted 1.300% contribution rate alongside the EDD 25% reserve adequacy target. | 6 |
| `quintile_incidence_2026.csv` | Illustrative 2026 California worker wage-group shares of uncapped SDI payroll contributions, stylized expansion benefit shares, added payroll taxes at both the exact `+0.04549 pp` rate (`$623.9M` sum) and the `+0.04500 pp` display rate (`$617.2M` sum), gross benefit gains (`$602.8M` sum), net benefit transfers (`-$21.1M` sum), and net household transfers after crowd-out (`$422.0M` sum). | 5 |
| `parameter_sensitivity_2026.csv` | One-at-a-time parameter sensitivity swings around the 2026 Expected benchmark for extension take-up rate (`25%` to `100%`), employer crowd-out (`50%` to `0%`), and extensive-margin new claims (`5%` to `20%`). | 3 |
| `peer_state_comparison_2026.csv` | Statutory comparison of California's 8-week and expanded 12-week PFL program against Washington, Colorado, New York, and New Jersey in 2026. | 6 |
