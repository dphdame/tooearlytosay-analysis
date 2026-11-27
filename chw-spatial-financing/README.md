# Why Flat Medi-Cal Rates Underfund Community Health Care (`chw-spatial-financing`)

Replication code, raw and processed datasets, and publication figures for the Too Early To Say study:
**[Why Flat Medi-Cal Rates Underfund Community Health Care](https://tooearlytosay.com/research/health-policy/chw-spatial-financing-medi-cal/)**

## Three-Tier Analytical Provenance

1. **Tier 1 — Observed Administrative & Spatial Inputs (`data/raw/`):**
   - **Statutory Medi-Cal Fee Schedule (`DHCS SPA 22-0001`):** CPT `98960`–`98962` (`$26.66` per 30-minute individual unit; `$31.74` per 30-minute health education unit with modifier `U2`).
   - **HCAI Prevention Quality Indicators (`2024`):** Observed county adult hospital discharges and rates per 100,000 in `data/raw/chw_county_benchmarks_2024.json` (`279,905` PQI 90 overall stays = `902.5` per 100,000 across `N = 31,012,717` adults; `221,844` PQI 92 chronic stays = `715.3` per 100,000).
   - **BLS QCEW Wages & DHCS Medi-Cal Eligibles (`2024`–`2026`):** County all-industry and NAICS 62 healthcare weekly wages (`$1,772` and `$1,258` statewide) and certified Medi-Cal eligibles (`13,267,227` total; `8,744,615` adults).
   - **Census Tract Geometry, ACS Population & Cal-ITP Transit Stops (`9,039` California tracts, `FIPS 06001`–`06115`):** 11-digit zero-padded Census tract GEOIDs (`06001400100` to `06115041102`), 2023 TIGER/Line land area (`land_area_sqmi`), 2019–2023 ACS 5-Year population (`B01003_001E`), and 64,060 Cal-ITP GTFS transit stops in `data/raw/ca_tracts_sprawl_calitp_part[1-3].csv`.
2. **Tier 2 — Constructed County Cost & Wage Benchmarks:**
   - **Loaded CHW Compensation (`chw_loaded_cost`):** Deterministic compensation formula anchored to BLS QCEW / MIT Living Wage base salary tiers (`$48,000` rural floor to `$64,000` Bay Area base; `$54,000` statewide) plus salary-proportional fringe benefits, clinical supervision (`$19,000` at the `$54,000` statewide base), and 10% indirect overhead (`1.83912 * Base`), plus `$4,406.20` fixed training/equipment/onboarding (`round(1.83912 * Base + 4406.2)`). This schedule reproduces the SHA-pinned upstream benchmark (`data/raw/chw_county_benchmarks_2024.json`) within ±$1 for every `$48,000`–`$59,000` tier. The `$64,000` Bay Area tier (San Francisco, San Mateo) is the one exception: the schedule gives `$122,110`, while the upstream benchmark tabulates `$122,102`. The upstream file has no component breakdown that explains the `$8` gap, so the panel uses the upstream value as given; the build checks only that the gap is still exactly `-$8`, which detects a changed input but does not independently derive `$122,102`. Values range from **`$92,684`** to **`$122,102`** (`$103,719` statewide).
   - **GPCI-Aligned Composite Cost Index (`composite_cost_index`):** Weighted average of `56%` NAICS 62 healthcare wages, `30%` HUD 2-bedroom Fair Market Rents, and `14%` all-industry wages (`79.6` in Trinity County to `186.0` in San Francisco County) from `data/raw/_summary.json`.
3. **Tier 3 — Parametric Spatial-Accounting & Utilization Scenarios:**
   - **Field & Clinic Billing Scenarios:** Modeled across **Scenario 0** (Zero-Travel Field Benchmark: `8.3%` to `11.0%`), **Scenario C** (Conservative 250 visits/yr, `$0.26/mi` variable vehicle cost: `7.7%` to `9.9%`), **Scenario B2** (330 visits/yr, `$0.26/mi` variable cost: `5.7%` to `9.2%`), **Scenario A** (Baseline 330 visits/yr, `$0.67/mi` IRS mileage: `3.2%` to `8.9%`), **Scenario D** (Unchained 360 visits/yr, 24-mi cap, 45% max travel loss, `$0.67/mi`: `0.0%` to `8.4%`), and **Scenario 3** (Dense Clinic 75-patient panel: `38.1%` to `50.2%`).
   - **Acute-Care Offset Scenarios:** Compares **Scenario 4** (150-adult general neighborhood caseload scaled to observed county PQI 92 chronic rates: `$3,000` to `$19,200` in Year-1 Medi-Cal offsets) against an **Illustrative High-Risk Post-Discharge Cohort Scenario** (55 chronically ill patients matching Kangovi et al. 2018, 2020 trial criteria, indexed to each county's observed HCAI PQI 90 rate: `$35,380` in Mono and `$67,440` in San Mateo to `$107,006` at the statewide PQI 90 mean and `$187,287` in Butte).

## Directory Structure
```text
chw-spatial-financing/
├── README.md
├── requirements.txt
├── code/
│   ├── 01_build_chw_spatial_panel.py              # Verifies SHA-256, 11-digit GEOIDs/FIPS, and builds all 3 CSVs
│   └── 02_generate_figures.py                     # Generates stacked web-first Figures 1 & 2 (< 175 KB .webp)
├── data/
│   ├── raw/
│   │   ├── chw_county_benchmarks_2024.json        # 58-county HCAI PQI, BLS QCEW, DHCS & CHW cost benchmarks
│   │   ├── _summary.json                          # 58-county GPCI-weighted cost index & provider participation
│   │   ├── ca_tracts_sprawl_calitp_part1.csv      # Tracts 1-3,013 (11-digit GEOID, TIGER/Line, ACS, Cal-ITP GTFS)
│   │   ├── ca_tracts_sprawl_calitp_part2.csv      # Tracts 3,014-6,026
│   │   └── ca_tracts_sprawl_calitp_part3.csv      # Tracts 6,027-9,039
│   └── processed/
│       ├── ca_58_counties_chw_spatial.csv         # 58-county + STATEWIDE spatial-fiscal & PQI-indexed panel
│       ├── within_county_tract_quintiles_sb_sbd.csv # Q1-Q5 tract density quintiles for San Bernardino & Santa Barbara
│       └── chw_scenario_sensitivity_summary.csv   # Cross-county sensitivity summary (Scenarios 0, B1, B2, A, C, D, 3)
└── figures/
    ├── fig1_58_county_wage_distance_squeeze.webp  # Figure 1: 58-county labor squeeze vs. windshield loss (2x1 stack)
    └── fig2_within_county_tract_dispersion.webp   # Figure 2: Q1-Q5 tract density dispersion in SB & SBD (2x1 stack)
```

## Reproducing the Analysis
```bash
pip install -r requirements.txt
python3 code/01_build_chw_spatial_panel.py
python3 code/02_generate_figures.py
```
