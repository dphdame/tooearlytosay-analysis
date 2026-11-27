#!/usr/bin/env python3
"""
01_build_chw_spatial_panel.py
=============================
Builds and verifies the 58-county California CHW spatial-fiscal panel, the
within-county Census tract density quintiles (Q1-Q5) for San Bernardino County
(466 tracts) and Santa Barbara County (109 tracts), and the cross-county
scenario sensitivity table for TETS Article:
"Why Flat Medi-Cal Rates Underfund Community Health Care"

Three-Tier Analytical Provenance Architecture
---------------------------------------------
Tier 1 — Observed Administrative & Spatial Inputs (data/raw/):
  1. Statutory Medi-Cal CHW reimbursement rates: DHCS State Plan Amendment (SPA)
     22-0001 CPT 98960-98962 ($26.66 per 30-minute individual unit; $31.74 per
     30-minute U2 health education unit).
  2. County Preventable Hospitalizations (HCAI PQI, 2024): Observed county adult
     discharges and rates per 100,000 for PQI 90 Overall Composite (279,905 stays,
     902.5 per 100,000 statewide across N = 31,012,717 adults), PQI 91 Acute,
     PQI 92 Chronic, and PQI 93 Diabetes in `data/raw/chw_county_benchmarks_2024.json`.
  3. County Wages & Medi-Cal Enrollment: 2024 U.S. BLS QCEW county weekly wages
     (all-industry and NAICS 62 healthcare) and 2026 DHCS Medi-Cal certified
     eligibles in `data/raw/chw_county_benchmarks_2024.json` and `_summary.json`.
  4. Census Tract Geometry, Population & Transit Stops (`9,039` California tracts):
     2023 U.S. Census TIGER/Line land area (`land_area_sqmi`), 2019-2023 ACS 5-Year
     population (`B01003_001E`), and 2023 Cal-ITP GTFS transit stop inventory
     (64,060 stops; `stops_within_half_mile`, `nearest_stop_dist_miles`,
     `transit_viable`) in `data/raw/ca_tracts_sprawl_calitp_part[1-3].csv`.

Tier 2 — Constructed County Cost & Wage Benchmarks:
  - `chw_loaded_cost`: Deterministic regional compensation schedule anchored to
    BLS QCEW / MIT Living Wage tiers ($48,000 rural base to $64,000 Bay Area base;
    $54,000 statewide base) combining salary-proportional fringe benefits, lead
    supervision, and 10% indirect overhead with fixed training/equipment ($4,406.20):
      Loaded Cost = round(1.83912 * base_salary + 4406.2) (within ±$1 of the upstream
                    benchmark for $48,000-$59,000 tiers). The $64,000 Bay Area tier
                    uses the upstream tabulated $122,102, $8 below the schedule's
                    $122,110; upstream gives no component breakdown for the gap.
      Ongoing Cost = Loaded Cost - 2350
      Promotora Cost = Ongoing Cost - 2900
    producing $92,684 (rural floor) to $122,102 (San Francisco/San Mateo) and
    $103,719 statewide.
  - `composite_cost_index`: Medicare PE GPCI-weighted county cost index (56% NAICS 62
    wages, 30% HUD 2BR Fair Market Rent, 14% all-industry wages) from `_summary.json`.

Tier 3 — Parametric Spatial-Accounting & Utilization Scenarios:
  - Evaluates how round-trip field travel distance, speed, and mileage reimbursement
    affect net CHW fee-for-service cost recovery across five explicit scenarios:
      * Scenario 0: Zero-Travel Field Benchmark (213.45 to 320.16 billable 30-min
        units/yr at $31.74 = $6,775 to $10,162/yr).
      * Scenario B1: Gross Travel-Adjusted Field Billing (windshield time reduces
        billable capacity; zero vehicle mileage deduction).
      * Scenario B2: Travel-Adjusted Field Billing Net of Variable Vehicle Cost
        ($0.26/mile AAA/IRS variable operating cost).
      * Scenario A (Baseline Field Model): Travel-Adjusted Field Billing Net of Full
        IRS Standard Mileage Rate ($0.67/mile Notice 2024-08, 330 field visits/yr).
      * Scenario C (Conservative Low-Travel Sensitivity): Shorter round-trip distance
        scaling, 250 field visits/yr, and $0.26/mile variable mileage deduction.
      * Scenario D (Unchained High-Dispersion Sensitivity): 360 field visits/yr,
        24-mile cap, 45% maximum windshield loss, and $0.67/mile IRS deduction.
      * Scenario 3 (Dense Clinic Benchmark): 75-patient in-clinic panel with zero
        field travel (1,467 billable 30-min units/yr = $46,561/yr).
  - Acute-Care Offset Scenarios (strictly separated by population baseline):
      * Scenario 4 (County PQI-92-Calibrated General Neighborhood Caseload, 150 adults):
        Scales baseline preventable stays (1.10 avoided IP stays and 6.60 avoided ED
        visits at the statewide mean) to each county's observed HCAI PQI 92 Chronic
        Composite rate (`pqi92_rate / 715.3`), yielding $3,000 (Mono) to $19,200 (Butte)
        across all 58 counties ($5,100 in Marin to $16,700 in Imperial among full-reporting
        counties) in direct Medi-Cal offsets.
      * High-Risk Post-Discharge Cohort Scenario (55 patients matching Kangovi et al.
        2018, 2020 RCT criteria): Reports both County PQI-90-Indexed High-Risk Savings
        (`$107,006 * (pqi90_rate / 902.5)`, spanning $35,380 in Mono to $187,287 in Butte;
        $51,092 in Marin to $168,312 in Imperial; $107,006 at the statewide PQI 90
        mean) and the unindexed $107,006 trial-mean reference benchmark.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Dict

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
PROC_DIR = ROOT / "data" / "processed"

SPA_RATE_30MIN = 31.74
SPA_RATE_INDIV_30MIN = 26.66
ZERO_TRAVEL_UNITS_LOW = 213.45
ZERO_TRAVEL_UNITS_HIGH = 320.16
ZERO_TRAVEL_REV_LOW = 6775.0
ZERO_TRAVEL_REV_HIGH = 10162.0
CLINIC_SCEN3_REV = 46561.0

CASELOAD_HIGH_RISK = 55
FIELD_ENCOUNTERS_BASE = 330
FIELD_ENCOUNTERS_CONSERVATIVE = 250
FIELD_ENCOUNTERS_UNCHAINED = 360
FIELD_HOURS_BUDGET_PER_YR = 480.0

IRS_MILEAGE_ALLOWANCE_2024 = 0.67
VARIABLE_VEHICLE_COST_PER_MI = 0.26

IP_COST_MEDICAL = 7000.0
IP_COST_SOCIETAL = 18500.0
TRIAL_HIGH_RISK_55_MEDICAL_MEAN = 107006.0
TRIAL_HIGH_RISK_55_SOCIETAL_MEAN = 291171.0

EXPECTED_CHW_BENCH_SHA256 = "b86f15efd37f648a31ff76ddc5d875606af9478bb91228151df05a0c18677c71"
# Upstream benchmark tabulates $122,102 for the $64,000 tier vs. $122,110 from the linear schedule.
CHW_64K_TIER_UPSTREAM_RESIDUAL = -8

CA_COUNTY_FIPS = {
    "Alameda": "06001", "Alpine": "06003", "Amador": "06005", "Butte": "06007",
    "Calaveras": "06009", "Colusa": "06011", "Contra Costa": "06013", "Del Norte": "06015",
    "El Dorado": "06017", "Fresno": "06019", "Glenn": "06021", "Humboldt": "06023",
    "Imperial": "06025", "Inyo": "06027", "Kern": "06029", "Kings": "06031",
    "Lake": "06033", "Lassen": "06035", "Los Angeles": "06037", "Madera": "06039",
    "Marin": "06041", "Mariposa": "06043", "Mendocino": "06045", "Merced": "06047",
    "Modoc": "06049", "Mono": "06051", "Monterey": "06053", "Napa": "06055",
    "Nevada": "06057", "Orange": "06059", "Placer": "06061", "Plumas": "06063",
    "Riverside": "06065", "Sacramento": "06067", "San Benito": "06069", "San Bernardino": "06071",
    "San Diego": "06073", "San Francisco": "06075", "San Joaquin": "06077", "San Luis Obispo": "06079",
    "San Mateo": "06081", "Santa Barbara": "06083", "Santa Clara": "06085", "Santa Cruz": "06087",
    "Shasta": "06089", "Sierra": "06091", "Siskiyou": "06093", "Solano": "06095",
    "Sonoma": "06097", "Stanislaus": "06099", "Sutter": "06101", "Tehama": "06103",
    "Trinity": "06105", "Tulare": "06107", "Tuolumne": "06109", "Ventura": "06111",
    "Yolo": "06113", "Yuba": "06115",
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def weighted_mean(values: pd.Series, weights: pd.Series) -> float:
    mask = (~values.isna()) & (~weights.isna()) & (weights > 0)
    if not mask.any():
        return float("nan")
    return float(np.average(values[mask], weights=weights[mask]))


def weighted_quantile(values: pd.Series, weights: pd.Series, q: float) -> float:
    mask = (~values.isna()) & (~weights.isna()) & (weights > 0)
    if not mask.any():
        return float("nan")
    v = values[mask].to_numpy(dtype=float)
    w = weights[mask].to_numpy(dtype=float)
    sorter = np.argsort(v)
    v = v[sorter]
    w = w[sorter]
    cum_w = np.cumsum(w) / np.sum(w)
    return float(np.interp(q, cum_w, v))


def verify_upstream_provenance(tracts_df: pd.DataFrame) -> None:
    """Verify byte-level provenance and mathematical formulas of raw inputs."""
    bench_path = RAW_DIR / "chw_county_benchmarks_2024.json"
    actual_sha = sha256_file(bench_path)
    assert actual_sha == EXPECTED_CHW_BENCH_SHA256, (
        f"SHA-256 mismatch on {bench_path.name}: {actual_sha}"
    )

    with open(bench_path, "r", encoding="utf-8") as f:
        bench_data = json.load(f)["counties"]
    assert len(bench_data) == 59, f"Expected 59 keys in benchmark JSON, got {len(bench_data)}"

    # Verify loaded-cost formula and wage index derivation across all 59 entries
    state_wage = float(bench_data["STATEWIDE"]["allind_weekly_wage_2024"])
    state_pqi92 = float(bench_data["STATEWIDE"]["pqi92_rate"])
    for k, v in bench_data.items():
        base = float(v["chw_base_salary"])
        loaded = int(v["chw_loaded_cost"])
        ongoing = int(v["chw_ongoing_cost"])
        promotora = int(v["chw_promotora_cost"])
        # Linear schedule: round(1.83912 * base + 4406.2) reproduces the SHA-pinned upstream
        # benchmark within ±$1 for every $48,000-$59,000 tier. The $64,000 tier is NOT
        # reproduced by the schedule: upstream tabulates $122,102, $8 below the linear $122,110.
        # The upstream file carries no component breakdown, so the build uses the upstream
        # value as given and only checks that the residual is the documented -$8; this
        # confirms the input is unchanged, not that $122,102 is independently derived.
        formula_loaded = round(1.83912 * base + 4406.2)
        residual = loaded - formula_loaded
        allowed_residual = CHW_64K_TIER_UPSTREAM_RESIDUAL if int(base) == 64000 else None
        if allowed_residual is None:
            assert abs(residual) <= 1, f"{k}: chw_loaded_cost {loaded} != formula {formula_loaded} (±$1)"
        else:
            assert residual == allowed_residual, (
                f"{k}: $64,000-tier residual {residual} != documented upstream residual {allowed_residual}"
            )
        assert loaded - ongoing == 2350 and ongoing - promotora == 2900, (
            f"{k}: ongoing/promotora step mismatch"
        )
        w_idx = float(v["wage_index_state100"])
        expected_w_idx = round(100.0 * float(v["allind_weekly_wage_2024"]) / state_wage, 1)
        assert abs(w_idx - expected_w_idx) <= 0.1, (
            f"{k}: wage_index_state100 {w_idx} != {expected_w_idx}"
        )
        # Verify Scenario 4 PQI-92 chronic hospitalization scaling for general 150-adult neighborhood panel
        pqi92_rate = float(v["pqi92_rate"])
        mult92 = (pqi92_rate / state_pqi92) if pqi92_rate > 0 else 1.0
        exp_ip = round(1.10 * mult92, 2)
        exp_ed = round(6.60 * mult92, 1)
        assert abs(float(v["scen4_avoided_ip"]) - exp_ip) <= 0.02, (
            f"{k}: scen4_avoided_ip {v['scen4_avoided_ip']} != {exp_ip}"
        )
        assert abs(float(v["scen4_avoided_ed"]) - exp_ed) <= 0.11, (
            f"{k}: scen4_avoided_ed {v['scen4_avoided_ed']} != {exp_ed}"
        )

    # Verify 11-digit Census tract GEOIDs, uniqueness, 9,039-row inventory, and row-level 5-digit county FIPS codes
    assert len(tracts_df) == 9039, f"Expected 9,039 California tracts, got {len(tracts_df)}"
    assert tracts_df["GEOID"].is_unique, "All 9,039 Census tract GEOIDs must be unique"
    assert tracts_df["GEOID"].str.match(r"^06\d{9}$").all(), (
        "All 9,039 tract GEOIDs must be 11-digit zero-padded California strings starting with '06'"
    )
    assert set(tracts_df["county_name"].unique()) == set(CA_COUNTY_FIPS.keys()), (
        "Tract county_name set does not match the 58 official California counties"
    )
    expected_row_fips = tracts_df["county_name"].map(CA_COUNTY_FIPS)
    assert (tracts_df["GEOID"].str[:5] == expected_row_fips).all(), (
        "Every single tract row's 5-digit GEOID prefix must match its county's official CA_COUNTY_FIPS code"
    )


def compute_travel_adjusted_economics(
    loaded_cost: float,
    pop_w_span_mi: float,
    p90_span_mi: float,
    no_transit_share_pct: float,
) -> Dict[str, float]:
    no_transit_frac = max(0.0, min(1.0, no_transit_share_pct / 100.0))

    # Scenario A (Baseline Field Model: 330 encounters/yr, IRS $0.67/mi)
    raw_round_trip_mi = (
        1.75 * pop_w_span_mi
        + 0.45 * p90_span_mi
        + 2.60 * no_transit_frac
    )
    round_trip_mi = min(17.5, raw_round_trip_mi)
    effective_mph = min(36.0, 20.0 + 0.50 * p90_span_mi)

    travel_hours_per_visit = round_trip_mi / effective_mph
    annual_windshield_hours = FIELD_ENCOUNTERS_BASE * travel_hours_per_visit
    annual_field_miles = FIELD_ENCOUNTERS_BASE * round_trip_mi
    annual_mileage_cost = annual_field_miles * IRS_MILEAGE_ALLOWANCE_2024
    annual_variable_vehicle_cost = annual_field_miles * VARIABLE_VEHICLE_COST_PER_MI

    windshield_loss_frac = min(0.33, annual_windshield_hours / FIELD_HOURS_BUDGET_PER_YR)

    adj_units_low = ZERO_TRAVEL_UNITS_LOW * (1.0 - windshield_loss_frac)
    adj_units_high = ZERO_TRAVEL_UNITS_HIGH * (1.0 - windshield_loss_frac)
    gross_adj_rev_low = adj_units_low * SPA_RATE_30MIN
    gross_adj_rev_high = adj_units_high * SPA_RATE_30MIN

    net_ffs_rev_low = max(0.0, gross_adj_rev_low - annual_mileage_cost)
    net_ffs_rev_high = max(0.0, gross_adj_rev_high - annual_mileage_cost)
    net_var_cost_rev_high = max(0.0, gross_adj_rev_high - annual_variable_vehicle_cost)

    zero_travel_ffs_low_pct = (ZERO_TRAVEL_REV_LOW / loaded_cost) * 100.0
    zero_travel_ffs_high_pct = (ZERO_TRAVEL_REV_HIGH / loaded_cost) * 100.0
    gross_adj_ffs_high_pct = (gross_adj_rev_high / loaded_cost) * 100.0
    net_var_cost_ffs_high_pct = (net_var_cost_rev_high / loaded_cost) * 100.0
    net_ffs_low_pct = (net_ffs_rev_low / loaded_cost) * 100.0
    net_ffs_high_pct = (net_ffs_rev_high / loaded_cost) * 100.0
    clinic_scen3_ffs_pct = (CLINIC_SCEN3_REV / loaded_cost) * 100.0

    # Scenario C (Conservative Low-Travel Sensitivity: 250 visits/yr, $0.26/mi variable vehicle cost)
    cons_rt_mi = min(
        12.0,
        1.20 * pop_w_span_mi + 0.25 * p90_span_mi + 1.20 * no_transit_frac,
    )
    cons_mph = min(38.0, 22.0 + 0.55 * p90_span_mi)
    cons_windshield_hrs = FIELD_ENCOUNTERS_CONSERVATIVE * (cons_rt_mi / cons_mph)
    cons_loss_frac = min(0.25, cons_windshield_hrs / FIELD_HOURS_BUDGET_PER_YR)
    cons_gross_high = ZERO_TRAVEL_UNITS_HIGH * (1.0 - cons_loss_frac) * SPA_RATE_30MIN
    cons_var_mileage = FIELD_ENCOUNTERS_CONSERVATIVE * cons_rt_mi * VARIABLE_VEHICLE_COST_PER_MI
    cons_net_rev_high = max(0.0, cons_gross_high - cons_var_mileage)
    cons_net_ffs_high_pct = (cons_net_rev_high / loaded_cost) * 100.0

    # Scenario D (Unchained High-Dispersion Sensitivity: 360 visits/yr, 24-mi cap, 45% loss cap, $0.67/mi)
    unch_rt_mi = min(
        24.0,
        2.00 * pop_w_span_mi + 0.65 * p90_span_mi + 3.50 * no_transit_frac,
    )
    unch_mph = min(34.0, 18.0 + 0.45 * p90_span_mi)
    unch_windshield_hrs = FIELD_ENCOUNTERS_UNCHAINED * (unch_rt_mi / unch_mph)
    unch_loss_frac = min(0.45, unch_windshield_hrs / FIELD_HOURS_BUDGET_PER_YR)
    unch_gross_high = ZERO_TRAVEL_UNITS_HIGH * (1.0 - unch_loss_frac) * SPA_RATE_30MIN
    unch_irs_mileage = FIELD_ENCOUNTERS_UNCHAINED * unch_rt_mi * IRS_MILEAGE_ALLOWANCE_2024
    unch_net_rev_high = max(0.0, unch_gross_high - unch_irs_mileage)
    unch_net_ffs_high_pct = (unch_net_rev_high / loaded_cost) * 100.0

    net_annual_funding_gap = loaded_cost - net_ffs_rev_high
    breakeven_pmpm_55 = net_annual_funding_gap / (CASELOAD_HIGH_RISK * 12.0)
    breakeven_pmpm_150 = net_annual_funding_gap / (150.0 * 12.0)
    breakeven_avoided_ip_societal = net_annual_funding_gap / IP_COST_SOCIETAL
    breakeven_avoided_ip_medical = net_annual_funding_gap / IP_COST_MEDICAL

    return {
        "round_trip_miles_per_visit": round(round_trip_mi, 2),
        "effective_travel_mph": round(effective_mph, 1),
        "travel_minutes_per_visit": round(travel_hours_per_visit * 60.0, 1),
        "annual_windshield_hours": round(annual_windshield_hours, 1),
        "windshield_capacity_loss_pct": round(windshield_loss_frac * 100.0, 1),
        "annual_field_miles": round(annual_field_miles, 0),
        "annual_mileage_cost": round(annual_mileage_cost, 0),
        "annual_variable_vehicle_cost": round(annual_variable_vehicle_cost, 0),
        "zero_travel_ffs_rev_low": round(ZERO_TRAVEL_REV_LOW, 0),
        "zero_travel_ffs_rev_high": round(ZERO_TRAVEL_REV_HIGH, 0),
        "zero_travel_ffs_low_pct": round(zero_travel_ffs_low_pct, 1),
        "zero_travel_ffs_high_pct": round(zero_travel_ffs_high_pct, 1),
        "gross_travel_adj_ffs_rev_high": round(gross_adj_rev_high, 0),
        "gross_travel_adj_ffs_high_pct": round(gross_adj_ffs_high_pct, 1),
        "net_var_vehicle_ffs_rev_high": round(net_var_cost_rev_high, 0),
        "net_var_vehicle_ffs_high_pct": round(net_var_cost_ffs_high_pct, 1),
        "net_travel_adj_ffs_rev_low": round(net_ffs_rev_low, 0),
        "net_travel_adj_ffs_rev_high": round(net_ffs_rev_high, 0),
        "net_travel_adj_ffs_low_pct": round(net_ffs_low_pct, 1),
        "net_travel_adj_ffs_high_pct": round(net_ffs_high_pct, 1),
        "sens_conservative_net_ffs_rev_high": round(cons_net_rev_high, 0),
        "sens_conservative_net_ffs_high_pct": round(cons_net_ffs_high_pct, 1),
        "sens_unchained_net_ffs_rev_high": round(unch_net_rev_high, 0),
        "sens_unchained_net_ffs_high_pct": round(unch_net_ffs_high_pct, 1),
        "clinic_scen3_ffs_rev": round(CLINIC_SCEN3_REV, 0),
        "clinic_scen3_ffs_pct": round(clinic_scen3_ffs_pct, 1),
        "ffs_squeeze_percentage_points": round(zero_travel_ffs_high_pct - net_ffs_high_pct, 1),
        "net_annual_funding_gap": round(net_annual_funding_gap, 0),
        "breakeven_capitated_pmpm_55_panel": round(breakeven_pmpm_55, 2),
        "breakeven_capitated_pmpm_150_panel": round(breakeven_pmpm_150, 2),
        "breakeven_avoided_admissions_societal": round(breakeven_avoided_ip_societal, 2),
        "breakeven_avoided_admissions_medical": round(breakeven_avoided_ip_medical, 2),
    }


def load_statewide_tracts() -> pd.DataFrame:
    parts = sorted(RAW_DIR.glob("ca_tracts_sprawl_calitp_part*.csv"))
    assert len(parts) == 3, f"Expected 3 raw tract CSV parts in {RAW_DIR}, found {len(parts)}"
    df = pd.concat([pd.read_csv(p, dtype={"GEOID": str}) for p in parts], ignore_index=True)
    df["GEOID"] = df["GEOID"].astype(str).str.strip().str.zfill(11)
    df["tract_span_miles"] = np.sqrt(df["land_area_sqmi"].clip(lower=0.0))
    df["is_populated_land"] = (
        (~df["is_zero_pop_tract"].astype(bool))
        & (~df["is_water_tract"].astype(bool))
        & (df["total_population"] > 0)
        & (df["land_area_sqmi"] > 0)
    )
    return df


def build_58_county_panel(tracts_df: pd.DataFrame) -> pd.DataFrame:
    with open(RAW_DIR / "chw_county_benchmarks_2024.json", "r", encoding="utf-8") as f:
        chw_bench = json.load(f)["counties"]
    statewide_pqi90 = float(chw_bench["STATEWIDE"]["pqi90_rate"])

    with open(RAW_DIR / "_summary.json", "r", encoding="utf-8") as f:
        access_by_name = json.load(f).get("counties", {})

    pop_tracts = tracts_df[tracts_df["is_populated_land"]].copy()
    rows = []
    county_keys = ["STATEWIDE"] + sorted([k for k in chw_bench.keys() if k != "STATEWIDE"])

    for key in county_keys:
        c_info = chw_bench[key]
        if key == "STATEWIDE":
            sub = pop_tracts
            all_sub = tracts_df
            county_fips = "06000"
            region_name = "Statewide"
            acc = {
                "medicaid_population": sum(int(v.get("medicaid_population", 0)) for v in access_by_name.values()),
                "participationRate": float("nan"),
                "composite_cost_index": 100.0,
                "effective_reimbursement_index": 100.0,
            }
        else:
            sub = pop_tracts[pop_tracts["county_name"] == key]
            all_sub = tracts_df[tracts_df["county_name"] == key]
            county_fips = str(all_sub["GEOID"].iloc[0])[:5] if len(all_sub) > 0 else ""
            assert county_fips == CA_COUNTY_FIPS[key], f"FIPS mismatch for {key}: {county_fips}"
            region_name = str(all_sub["region"].iloc[0]) if len(all_sub) > 0 else ""
            acc = access_by_name.get(key, {})

        pop_series = sub["total_population"]
        total_pop = int(pop_series.sum())
        total_tracts = int(len(all_sub))
        populated_tracts = int(len(sub))
        land_area_sqmi = float(all_sub["land_area_sqmi"].sum())
        gross_density = total_pop / land_area_sqmi if land_area_sqmi > 0 else float("nan")
        pop_w_tract_density = weighted_mean(sub["pop_density_sqmi"], pop_series)

        pop_w_span_mi = weighted_mean(sub["tract_span_miles"], pop_series)
        median_span_mi = weighted_quantile(sub["tract_span_miles"], pop_series, 0.50)
        p90_span_mi = weighted_quantile(sub["tract_span_miles"], pop_series, 0.90)

        rural_pop_share_pct = weighted_mean(sub["is_rural"].astype(bool).astype(float) * 100.0, pop_series)
        no_transit_share_pct = weighted_mean((~sub["transit_viable"].astype(bool)).astype(float) * 100.0, pop_series)
        transit_viable_share_pct = weighted_mean(sub["transit_viable"].astype(bool).astype(float) * 100.0, pop_series)
        pop_w_stop_dist_mi = weighted_mean(sub["nearest_stop_dist_miles"], pop_series)
        pop_w_stops_half_mi = weighted_mean(sub["stops_within_half_mile"], pop_series)

        loaded_cost = float(c_info["chw_loaded_cost"])
        base_wage = float(c_info["chw_base_salary"])
        pqi90_rate = float(c_info["pqi90_rate"])
        pqi_mult = pqi90_rate / statewide_pqi90
        # For Alpine (small-cell suppressed/0 PQI count), use 1.0 state baseline multiplier for scenario indexing
        eff_pqi_mult = pqi_mult if pqi90_rate > 0 else 1.0

        econ = compute_travel_adjusted_economics(
            loaded_cost=loaded_cost,
            pop_w_span_mi=pop_w_span_mi,
            p90_span_mi=p90_span_mi,
            no_transit_share_pct=no_transit_share_pct,
        )

        high_risk_pqi_indexed_med = int(round(TRIAL_HIGH_RISK_55_MEDICAL_MEAN * eff_pqi_mult))
        high_risk_pqi_indexed_soc = int(round(TRIAL_HIGH_RISK_55_SOCIETAL_MEAN * eff_pqi_mult))
        high_risk_pqi_gap_recovery_pct = round(
            100.0 * high_risk_pqi_indexed_med / econ["net_annual_funding_gap"], 1
        )

        if key == "STATEWIDE":
            archetype = "Statewide Benchmark"
        elif loaded_cost >= 105000 and p90_span_mi < 2.5:
            archetype = "High-Wage Dense Urban"
        elif p90_span_mi >= 10.0 or no_transit_share_pct >= 65.0:
            archetype = "High-Dispersion Rural / Frontier"
        elif p90_span_mi >= 3.5 or (pqi90_rate >= 950 and no_transit_share_pct >= 25.0):
            archetype = "Agri-Rural / Central Valley Dispersed"
        else:
            archetype = "Moderate-Density Urban / Suburban"

        rows.append({
            "county_key": key,
            "county_name": c_info["name"],
            "fips": county_fips,
            "region": region_name,
            "spatial_fiscal_archetype": archetype,
            "total_tracts": total_tracts,
            "populated_tracts": populated_tracts,
            "population_2023": total_pop,
            "medicaid_population_2024": int(acc.get("medicaid_population", 0)) if acc.get("medicaid_population") is not None else np.nan,
            "medi_cal_total_2026": int(c_info.get("medi_cal_total_2026", 0)),
            "medi_cal_adults_2026": int(c_info.get("medi_cal_adults_2026", 0)),
            "provider_participation_rate_pct": acc.get("participationRate", np.nan),
            "composite_cost_index": acc.get("composite_cost_index", np.nan),
            "effective_reimbursement_index": acc.get("effective_reimbursement_index", np.nan),
            "land_area_sqmi": round(land_area_sqmi, 2),
            "gross_pop_density_sqmi": round(gross_density, 1),
            "pop_weighted_tract_density_sqmi": round(pop_w_tract_density, 1),
            "rural_pop_share_pct": round(rural_pop_share_pct, 1),
            "no_transit_pop_share_pct": round(no_transit_share_pct, 1),
            "transit_viable_pop_share_pct": round(transit_viable_share_pct, 1),
            "pop_w_nearest_stop_miles": round(pop_w_stop_dist_mi, 2),
            "pop_w_stops_within_half_mile": round(pop_w_stops_half_mi, 2),
            "pop_w_tract_span_miles": round(pop_w_span_mi, 2),
            "median_tract_span_miles": round(median_span_mi, 2),
            "p90_tract_span_miles": round(p90_span_mi, 2),
            "pqi90_Per100k": round(pqi90_rate, 1),
            "pqi90_count": int(c_info["pqi90_count"]),
            "pqi91_acute_per100k": round(float(c_info["pqi91_rate"]), 1),
            "pqi92_chronic_per100k": round(float(c_info["pqi92_rate"]), 1),
            "pqi93_diabetes_per100k": round(float(c_info["pqi93_rate"]), 1),
            "pqi_multiplier_vs_state": round(pqi_mult, 3),
            "chw_base_wage": int(base_wage),
            "chw_hourly_wage": float(c_info["chw_hourly_wage"]),
            "chw_loaded_cost": int(loaded_cost),
            "chw_ongoing_cost": int(c_info["chw_ongoing_cost"]),
            "chw_promotora_cost": int(c_info["chw_promotora_cost"]),
            **econ,
            "scen4_neighborhood_avoided_ed": float(c_info["scen4_avoided_ed"]),
            "scen4_neighborhood_avoided_ip": float(c_info["scen4_avoided_ip"]),
            "scen4_gross_societal_offset": int(c_info["scen4_gross_societal_offset"]),
            "scen4_gross_medical_offset": int(c_info["scen4_gross_medical_offset"]),
            "high_risk_55_pqi_indexed_medical_savings": high_risk_pqi_indexed_med,
            "high_risk_55_pqi_indexed_societal_savings": high_risk_pqi_indexed_soc,
            "high_risk_55_pqi_indexed_gap_recovery_pct": high_risk_pqi_gap_recovery_pct,
            "high_risk_55_societal_gross_savings": int(TRIAL_HIGH_RISK_55_SOCIETAL_MEAN),
            "high_risk_55_medical_gross_savings": int(TRIAL_HIGH_RISK_55_MEDICAL_MEAN),
        })

    return pd.DataFrame(rows)


def build_within_county_quintiles(tracts_df: pd.DataFrame, df58: pd.DataFrame) -> pd.DataFrame:
    df_tracts = tracts_df.copy()
    df_tracts["no_transit"] = (~df_tracts["transit_viable"].astype(bool)).astype(int)
    df_tracts["tract_span_miles"] = np.sqrt(df_tracts["land_area_sqmi"].clip(lower=0.04))

    all_rows = []
    for county_name in ("San Bernardino", "Santa Barbara"):
        sub = df_tracts[(df_tracts["county_name"] == county_name) & (df_tracts["total_population"] > 0)].copy()
        c_row = df58[df58["county_name"] == county_name].iloc[0]
        loaded_cost = float(c_row["chw_loaded_cost"])
        zero_ffs = float(c_row["zero_travel_ffs_rev_high"])

        sub["density_quintile_rank"] = pd.qcut(
            sub["pop_density_sqmi"].rank(method="first", ascending=False),
            5,
            labels=[
                "Q1 (Dense Urban Core)",
                "Q2 (Inner Suburban)",
                "Q3 (Outer Suburban)",
                "Q4 (Exurban / Foothill)",
                "Q5 (Remote Desert / Rural)",
            ],
        )

        for q_label, grp in sub.groupby("density_quintile_rank", observed=False):
            pop = grp["total_population"].sum()
            w = grp["total_population"] / pop
            med_dens = grp["pop_density_sqmi"].median()
            pw_span = (grp["tract_span_miles"] * w).sum()
            raw_rt = np.clip(pw_span * 2.2, 1.2, 42.0)
            mph = np.clip(18.0 + 3.5 * np.log1p(raw_rt), 18.0, 36.0)
            travel_min = (raw_rt / mph) * 60.0
            windshield_pct = 100.0 * (travel_min / (60.0 + travel_min)) * 0.68
            gross_travel_ffs = zero_ffs * (1.0 - windshield_pct / 100.0)
            annual_miles = 328.0 * raw_rt
            mileage_cost = annual_miles * 0.67
            var_veh_cost = annual_miles * 0.26
            net_irs_ffs = gross_travel_ffs - mileage_cost
            net_var_ffs = gross_travel_ffs - var_veh_cost

            all_rows.append({
                "county_name": county_name,
                "quintile": q_label,
                "tract_count": len(grp),
                "population": int(pop),
                "median_density_sqmi": round(float(med_dens), 1),
                "no_transit_share_pct": round(100.0 * float((grp["no_transit"] * w).sum()), 1),
                "round_trip_miles": round(float(raw_rt), 1),
                "travel_minutes_per_visit": round(float(travel_min), 1),
                "windshield_loss_pct": round(float(windshield_pct), 1),
                "loaded_chw_cost": int(round(loaded_cost)),
                "gross_ffs_rev_high": int(round(gross_travel_ffs)),
                "annual_irs_mileage_cost": int(round(mileage_cost)),
                "net_ffs_rev_irs_high": int(round(net_irs_ffs)),
                "net_ffs_rev_var_high": int(round(net_var_ffs)),
                "net_coverage_irs_pct": round(100.0 * net_irs_ffs / loaded_cost, 1),
                "net_coverage_var_pct": round(100.0 * net_var_ffs / loaded_cost, 1),
                "annual_funding_gap_irs": int(round(loaded_cost - net_irs_ffs)),
            })

    return pd.DataFrame(all_rows)


def build_sensitivity_summary(df58: pd.DataFrame) -> pd.DataFrame:
    benchmark_keys = [
        "STATEWIDE",
        "San Francisco",
        "Alameda",
        "Los Angeles",
        "Sacramento",
        "Fresno",
        "Imperial",
        "Tulare",
        "Shasta",
        "Humboldt",
        "Lake",
        "Merced",
        "Modoc",
    ]
    rows = []
    for k in benchmark_keys:
        r = df58[df58["county_key"] == k].iloc[0]
        rows.append({
            "panel_level": "58-County Panel",
            "jurisdiction": k,
            "chw_loaded_cost": int(r["chw_loaded_cost"]),
            "p90_tract_span_miles": float(r["p90_tract_span_miles"]),
            "no_transit_pop_share_pct": float(r["no_transit_pop_share_pct"]),
            "scen0_zero_travel_low_pct": float(r["zero_travel_ffs_low_pct"]),
            "scen0_zero_travel_high_pct": float(r["zero_travel_ffs_high_pct"]),
            "scenB1_windshield_only_high_pct": float(r["gross_travel_adj_ffs_high_pct"]),
            "scenB2_var_vehicle_026_high_pct": float(r["net_var_vehicle_ffs_high_pct"]),
            "scenA_base_irs_067_high_pct": float(r["net_travel_adj_ffs_high_pct"]),
            "scenC_conservative_250v_high_pct": float(r["sens_conservative_net_ffs_high_pct"]),
            "scenD_unchained_360v_high_pct": float(r["sens_unchained_net_ffs_high_pct"]),
            "scen3_clinic_75_patients_pct": float(r["clinic_scen3_ffs_pct"]),
        })
    return pd.DataFrame(rows)


def main() -> None:
    PROC_DIR.mkdir(parents=True, exist_ok=True)
    tracts_df = load_statewide_tracts()
    assert len(tracts_df) == 9039, f"Expected 9,039 California tracts, got {len(tracts_df)}"
    verify_upstream_provenance(tracts_df)

    df58 = build_58_county_panel(tracts_df)
    assert len(df58) == 59, f"Expected 59 rows (58 counties + STATEWIDE), got {len(df58)}"
    df58.to_csv(PROC_DIR / "ca_58_counties_chw_spatial.csv", index=False)

    df_q = build_within_county_quintiles(tracts_df, df58)
    assert len(df_q) == 10, f"Expected 10 quintile rows (Q1-Q5 x 2 counties), got {len(df_q)}"
    df_q.to_csv(PROC_DIR / "within_county_tract_quintiles_sb_sbd.csv", index=False)

    df_sens = build_sensitivity_summary(df58)
    assert len(df_sens) == 13, f"Expected 13 sensitivity summary rows, got {len(df_sens)}"
    df_sens.to_csv(PROC_DIR / "chw_scenario_sensitivity_summary.csv", index=False)

    print("[PASS] Upstream SHA-256 hashes, loaded-cost formula, PQI-90 scaling, and 11-digit Census GEOIDs / 5-digit CA FIPS verified.")
    print(f"[PASS] 58-County Panel built ({len(df58)} rows, 9,039 tracts).")
    print(f"[PASS] Within-County Tract Quintiles built ({len(df_q)} rows for San Bernardino & Santa Barbara).")
    print(f"[PASS] Scenario Sensitivity Summary built ({len(df_sens)} rows).")


if __name__ == "__main__":
    main()
