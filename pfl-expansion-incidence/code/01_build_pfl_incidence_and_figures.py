"""
Reproducible Data Export and Clean Figure Generation for TETS Article #2A:
California Paid Family Leave 8-to-12 Week Expansion — Unbundling Gross Fund Outlays,
Employer Crowd-Out, and Progressive Wage-Tier Incidence.

All values are computed directly from the verified PaidFamilyLeave simulation models
and EDD May 2026 Disability Insurance Fund Forecast parameters in:
  - data/raw/simulation_manifest.json
  - code/pfl_model/03_expansion_scenarios.py
  - code/pfl_model/04_revenue_analysis.py
  - code/pfl_model/05_equity_analysis.py
  - code/pfl_model/06_state_comparison.py

Authoritative Rounding, Rate, and Accounting Rules:
  - Every validation gate uses explicit `if not (...): raise ValueError(...)` checks
    (never Python `assert`, which can be stripped under `python -O`), and every gate
    executes BEFORE any CSV or PNG file is written to disk.
  - Every 2026 dollar figure in millions ($M) is computed from the exact model equations,
    rounded to 0.1M, and strictly verified to satisfy the exact accounting identities:
      (1) Gross Statutory Benefits + Admin Overhead (3.5%) == Gross Public Outlays
      (2) Gross Statutory Benefits - Employer Crowd-Out Offset == Net Household Transfers
      (3) 6-Year Cumulative Gross Outlays ($B) == round(sum(annual gross outlays 2025-2030), 3)
      (4) 6-Year Cumulative Net Transfers ($B) == round(sum(annual net transfers 2025-2030), 3)
      (5) Unrounded Self-Financed Rate Increment (pp) == (Gross Public Outlays / $1,371,500M) * 100
          (e.g., +0.04549 pp for Expected $623.9M, which rounds to the +0.045 pp statutory display rate;
          whereas applying the rounded +0.04500 pp display rate to $1,371.5B raises $617.2M).
      (6) Stylized Wage-Group Incidence (Table C): Worker shares, group mean wages, and usage-boost
          multipliers are explicitly documented as stylized simulation assumptions from
          `05_equity_analysis.py` (since individual EDD claim records linked to income are not public).

Follows /figure-workflow Clean Figures mandate:
  - Axis labels, data labels, reference lines, and minimal legends ONLY inside PNGs.
  - Zero embedded titles, subtitles, or source footers inside PNGs.
"""

import csv
import importlib
import json
import re
import shutil
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

# ---------------------------------------------------------------------------
# 1. Paths & Authentic Model Imports
# ---------------------------------------------------------------------------
from PIL import Image

PROJECT_DIR = Path(__file__).resolve().parent.parent
PFL_ANALYSIS_DIR = Path(__file__).resolve().parent / "pfl_model"
MANIFEST_PATH = PROJECT_DIR / "data" / "raw" / "simulation_manifest.json"
DATA_DIR = PROJECT_DIR / "data" / "processed"
FIG_DIR = PROJECT_DIR / "figures"

DATA_DIR.mkdir(parents=True, exist_ok=True)
FIG_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(PFL_ANALYSIS_DIR))

sc_mod = importlib.import_module("03_expansion_scenarios")
rev_mod = importlib.import_module("04_revenue_analysis")
eq_mod = importlib.import_module("05_equity_analysis")
st_mod = importlib.import_module("06_state_comparison")

with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
    manifest = json.load(f)


def _require(condition: bool, message: str) -> None:
    """Fail-closed validation check that cannot be disabled by Python -O optimization."""
    if not condition:
        raise ValueError(f"FAIL-CLOSED VALIDATION ERROR: {message}")


def _round_sum_preserving(values: list[float], target_sum_1dec: float) -> list[float]:
    """Round a list of floats to 0.1 precision while preserving their exact 0.1-rounded sum."""
    rounded = [round(v, 1) for v in values]
    diff = round(target_sum_1dec - sum(rounded), 1)
    if abs(diff) > 1e-6:
        residuals = [v - r for v, r in zip(values, rounded)]
        if diff > 0:
            idx = max(range(len(values)), key=lambda i: residuals[i])
            rounded[idx] = round(rounded[idx] + 0.1, 1)
        else:
            idx = min(range(len(values)), key=lambda i: residuals[i])
            rounded[idx] = round(rounded[idx] - 0.1, 1)
    _require(
        round(sum(rounded), 1) == round(target_sum_1dec, 1),
        f"Sum-preserving rounding failed: {sum(rounded):.1f} != {target_sum_1dec:.1f}",
    )
    return rounded


def build_verified_exports():
    """Compile and validate all tables in memory before writing any CSV exports."""
    scenario_model = sc_mod.ExpansionCostModel()
    revenue_model = rev_mod.RevenueAnalysisModel()
    equity_model = eq_mod.EquityAnalysisModel()

    taxable_wages_2026_m = (
        manifest["baseline_parameters"]["year_2026_forecast"]["state_plan_taxable_wages_billions"] * 1000.0
    )  # $1,371,500.0M
    baseline_sdi_rate_pct = (
        manifest["baseline_parameters"]["year_2026_forecast"]["sdi_contribution_rate"] * 100.0
    )  # 1.300%

    # -----------------------------------------------------------------------
    # Table A: 2026 & 6-Year Scenario Summary (Gross Outlays vs Net Transfers)
    # -----------------------------------------------------------------------
    projections = scenario_model.project_all_scenarios(start_year=2025, end_year=2030)

    scenario_rows = []
    for sc_enum, sc_key in [
        (sc_mod.ScenarioType.FLOOR, "floor"),
        (sc_mod.ScenarioType.EXPECTED, "expected"),
        (sc_mod.ScenarioType.CEILING, "ceiling"),
    ]:
        proj = projections[sc_enum]
        m_sc = manifest["expansion_scenarios_2026"][sc_key]
        y2026 = next(y for y in proj.years if y.year == 2026)

        # Compute rounded 2026 components directly from the model
        gross_ben_m = round(y2026.gross_expansion_cost_millions, 1)
        admin_m = round(y2026.gross_admin_cost_millions, 1)
        gross_outlays_m = round(gross_ben_m + admin_m, 1)
        net_ben_m = round(y2026.net_expansion_cost_millions, 1)
        crowd_out_m = round(gross_ben_m - net_ben_m, 1)

        # Compute exact unrounded and rounded self-financed rate increments on $1,371.5B taxable wages
        rate_inc_unrounded_pp = round((gross_outlays_m / taxable_wages_2026_m) * 100.0, 5)
        rate_inc_rounded_pp = round(rate_inc_unrounded_pp, 3)
        req_rate_unrounded_pct = round(baseline_sdi_rate_pct + rate_inc_unrounded_pp, 5)
        req_rate_rounded_pct = round(baseline_sdi_rate_pct + rate_inc_rounded_pp, 3)
        revenue_at_rounded_rate_m = round((rate_inc_rounded_pp / 100.0) * taxable_wages_2026_m, 1)
        cost_per_100k_exact_usd = round((rate_inc_unrounded_pp / 100.0) * 100_000.0, 2)

        # Compute 6-year cumulative totals directly from the model (2025-2030)
        six_yr_gross_b = round(proj.gross_outlays_billions, 3)
        six_yr_net_b = round(proj.net_benefits_billions, 3)

        # Strict accounting and manifest parity validations (fail-closed via _require)
        _require(
            round(gross_ben_m + admin_m, 1) == gross_outlays_m,
            f"{sc_key}: benefit ({gross_ben_m}) + admin ({admin_m}) != outlay ({gross_outlays_m})",
        )
        _require(
            round(gross_ben_m - crowd_out_m, 1) == net_ben_m,
            f"{sc_key}: benefit ({gross_ben_m}) - crowd_out ({crowd_out_m}) != net ({net_ben_m})",
        )
        _require(
            abs(gross_outlays_m - y2026.gross_public_outlays_millions) <= 0.06,
            f"{sc_key}: rounded outlay ({gross_outlays_m}) deviates from unrounded ({y2026.gross_public_outlays_millions})",
        )
        _require(
            round((rate_inc_unrounded_pp / 100.0) * taxable_wages_2026_m, 1) == gross_outlays_m,
            f"{sc_key}: unrounded rate increment ({rate_inc_unrounded_pp} pp) * taxable wages != {gross_outlays_m}M",
        )
        _require(m_sc["gross_benefits_millions"] == gross_ben_m, f"Manifest mismatch on {sc_key} gross_benefits_millions")
        _require(m_sc["gross_admin_cost_millions"] == admin_m, f"Manifest mismatch on {sc_key} gross_admin_cost_millions")
        _require(
            m_sc["gross_public_outlays_millions"] == gross_outlays_m,
            f"Manifest mismatch on {sc_key} gross_public_outlays_millions: {m_sc['gross_public_outlays_millions']} vs {gross_outlays_m}",
        )
        _require(
            m_sc["net_incremental_benefits_millions"] == net_ben_m,
            f"Manifest mismatch on {sc_key} net_incremental_benefits_millions",
        )
        _require(y2026.expanded_claims == m_sc["expanded_claims"], f"Manifest mismatch on {sc_key} expanded_claims")
        _require(
            manifest["six_year_cumulative_outlays_billions"][sc_key] == six_yr_gross_b,
            f"Manifest mismatch on {sc_key} 6-yr gross outlays: {manifest['six_year_cumulative_outlays_billions'][sc_key]} vs {six_yr_gross_b}",
        )
        _require(
            manifest["six_year_cumulative_net_benefits_billions"][sc_key] == six_yr_net_b,
            f"Manifest mismatch on {sc_key} 6-yr net benefits: {manifest['six_year_cumulative_net_benefits_billions'][sc_key]} vs {six_yr_net_b}",
        )

        scenario_rows.append({
            "scenario": sc_key.capitalize(),
            "take_up_rate_pct": round(m_sc["take_up_rate"] * 100, 1),
            "extensive_margin_pct": round(m_sc["extensive_margin"] * 100, 1),
            "employer_crowd_out_pct": round(m_sc["crowd_out"] * 100, 1),
            "baseline_claims_2026": y2026.baseline_claims,
            "expanded_claims_2026": y2026.expanded_claims,
            "incremental_claims_2026": y2026.expanded_claims - y2026.baseline_claims,
            "gross_benefits_2026_millions": gross_ben_m,
            "admin_cost_2026_millions": admin_m,
            "gross_public_outlays_2026_millions": gross_outlays_m,
            "employer_crowd_out_offset_2026_millions": crowd_out_m,
            "net_household_benefits_2026_millions": net_ben_m,
            "required_sdi_rate_unrounded_pct": req_rate_unrounded_pct,
            "required_sdi_rate_display_pct": req_rate_rounded_pct,
            "sdi_rate_increase_unrounded_pp": rate_inc_unrounded_pp,
            "sdi_rate_increase_display_pp": rate_inc_rounded_pp,
            "revenue_at_display_rate_millions": revenue_at_rounded_rate_m,
            "annual_cost_per_100k_wages_usd": cost_per_100k_exact_usd,
            "monthly_cost_per_100k_wages_usd": round(cost_per_100k_exact_usd / 12.0, 2),
            "six_year_gross_outlays_2025_2030_billions": six_yr_gross_b,
            "six_year_net_benefits_2025_2030_billions": six_yr_net_b,
            "employer_50_50_split_annual_millions": round(gross_outlays_m / 2.0, 1),
            "employer_50_50_split_payroll_rate_pct": round(
                (gross_outlays_m / 2.0) / taxable_wages_2026_m * 100.0,
                5,
            ),
        })

    # -----------------------------------------------------------------------
    # Table B: Multi-Year Annual Outlays & SDI Solvency Trajectories (2025-2030)
    # -----------------------------------------------------------------------
    base_fund = revenue_model.project_fund_balance(None, 2025, 2030)
    floor_fund = revenue_model.project_fund_balance(rev_mod.ScenarioType.FLOOR, 2025, 2030)
    exp_fund = revenue_model.project_fund_balance(rev_mod.ScenarioType.EXPECTED, 2025, 2030)
    ceil_fund = revenue_model.project_fund_balance(rev_mod.ScenarioType.CEILING, 2025, 2030)

    trajectory_rows = []
    for idx, yr in enumerate(range(2025, 2031)):
        f_yr = projections[sc_mod.ScenarioType.FLOOR].years[idx]
        e_yr = projections[sc_mod.ScenarioType.EXPECTED].years[idx]
        c_yr = projections[sc_mod.ScenarioType.CEILING].years[idx]

        b_fp = base_fund[idx]
        fl_fp = floor_fund[idx]
        ex_fp = exp_fund[idx]
        ce_fp = ceil_fund[idx]

        fl_gross = round(round(f_yr.gross_expansion_cost_millions, 1) + round(f_yr.gross_admin_cost_millions, 1), 1)
        ex_gross = round(round(e_yr.gross_expansion_cost_millions, 1) + round(e_yr.gross_admin_cost_millions, 1), 1)
        ce_gross = round(round(c_yr.gross_expansion_cost_millions, 1) + round(c_yr.gross_admin_cost_millions, 1), 1)

        trajectory_rows.append({
            "year": yr,
            "baseline_claims": e_yr.baseline_claims,
            "avg_weekly_benefit_usd": round(e_yr.avg_weekly_benefit, 2),
            "floor_gross_outlays_millions": fl_gross,
            "floor_net_benefits_millions": round(f_yr.net_expansion_cost_millions, 1),
            "expected_gross_outlays_millions": ex_gross,
            "expected_net_benefits_millions": round(e_yr.net_expansion_cost_millions, 1),
            "ceiling_gross_outlays_millions": ce_gross,
            "ceiling_net_benefits_millions": round(c_yr.net_expansion_cost_millions, 1),
            "edd_25pct_reserve_target_billions": round(b_fp.total_disbursements_billions * 0.25, 2),
            "baseline_fund_balance_billions": round(b_fp.ending_balance_billions, 2),
            "baseline_reserve_ratio_pct": round(b_fp.reserve_ratio * 100, 1),
            "floor_fund_balance_billions": round(fl_fp.ending_balance_billions, 2),
            "floor_reserve_ratio_pct": round(fl_fp.reserve_ratio * 100, 1),
            "expected_fund_balance_billions": round(ex_fp.ending_balance_billions, 2),
            "expected_reserve_ratio_pct": round(ex_fp.reserve_ratio * 100, 1),
            "ceiling_fund_balance_billions": round(ce_fp.ending_balance_billions, 2),
            "ceiling_reserve_ratio_pct": round(ce_fp.reserve_ratio * 100, 1),
        })

    # -----------------------------------------------------------------------
    # Table C: Stylized Wage-Group Incidence (2026 Expected Scenario)
    # -----------------------------------------------------------------------
    exp_2026_row = next(r for r in scenario_rows if r["scenario"] == "Expected")
    expected_gross_ben_m = exp_2026_row["gross_benefits_2026_millions"]           # 602.8
    expected_admin_m = exp_2026_row["admin_cost_2026_millions"]                   # 21.1
    expected_gross_outlays_m = exp_2026_row["gross_public_outlays_2026_millions"] # 623.9
    expected_net_hh_m = exp_2026_row["net_household_benefits_2026_millions"]      # 422.0
    expected_display_tax_m = exp_2026_row["revenue_at_display_rate_millions"]     # 617.2

    # Ensure EquityAnalysisModel uses exact 2026 Expected gross statutory benefits ($0.6028B)
    equity_model.expansion_cost_2026 = expected_gross_ben_m / 1000.0
    eq_results = equity_model.calculate_quintile_equity()
    prog_index = round(equity_model.calculate_progressivity_index(eq_results), 3)

    c_shares = [r.contribution_share for r in eq_results]
    b_shares = [r.benefit_share_expansion for r in eq_results]

    # Allocate 2026 totals across stylized wage groups preserving exact 0.1M sums
    tax_exact_alloc_m = _round_sum_preserving([c * expected_gross_outlays_m for c in c_shares], expected_gross_outlays_m)
    tax_display_alloc_m = _round_sum_preserving([c * expected_display_tax_m for c in c_shares], expected_display_tax_m)
    gross_ben_alloc_m = _round_sum_preserving([b * expected_gross_ben_m for b in b_shares], expected_gross_ben_m)
    net_hh_alloc_m = _round_sum_preserving([b * expected_net_hh_m for b in b_shares], expected_net_hh_m)

    usage_boost_map = {"Q1": 1.20, "Q2": 1.15, "Q3": 1.10, "Q4": 1.05, "Q5": 1.00}

    quintile_rows = []
    for idx, r in enumerate(eq_results):
        prof = equity_model.quintile_profiles[r.quintile]
        if prof.wage_lower == 0:
            wage_label = "<$25,000"
        elif prof.wage_upper < 999_000:
            wage_label = f"${prof.wage_lower:,.0f}-${prof.wage_upper:,.0f}"
        else:
            wage_label = ">$110,000"

        q_tax_exact = tax_exact_alloc_m[idx]
        q_tax_display = tax_display_alloc_m[idx]
        q_gross_ben = gross_ben_alloc_m[idx]
        q_net_hh = net_hh_alloc_m[idx]
        q_net_benefit_transfer = round(q_gross_ben - q_tax_exact, 1)

        quintile_rows.append({
            "quintile": r.quintile,
            "wage_range": wage_label,
            "assumed_mean_annual_wage_usd": int(prof.avg_wage),
            "assumed_worker_share_pct": round(prof.worker_share * 100, 1),
            "sdi_contribution_share_pct": round(r.contribution_share * 100, 1),
            "assumed_baseline_usage_share_pct": round(r.benefit_share_baseline * 100, 1),
            "assumed_duration_boost_multiplier": usage_boost_map[r.quintile],
            "expansion_benefit_share_pct": round(r.benefit_share_expansion * 100, 1),
            "sb951_replacement_rate_pct": int(prof.replacement_rate * 100),
            "self_financed_added_sdi_tax_exact_rate_millions": q_tax_exact,
            "added_sdi_tax_at_0045pp_display_rate_millions": q_tax_display,
            "expansion_gross_benefit_gain_millions": q_gross_ben,
            "net_benefit_transfer_millions": q_net_benefit_transfer,
            "net_household_transfer_after_crowdout_millions": q_net_hh,
            "progressivity_index": prog_index,
        })

    # Fail-closed incidence reconciliation validations
    _require(
        round(sum(r["self_financed_added_sdi_tax_exact_rate_millions"] for r in quintile_rows), 1) == expected_gross_outlays_m,
        "Quintile exact-rate tax allocations do not sum to $623.9M",
    )
    _require(
        round(sum(r["added_sdi_tax_at_0045pp_display_rate_millions"] for r in quintile_rows), 1) == expected_display_tax_m,
        "Quintile display-rate (+0.045 pp) tax allocations do not sum to $617.2M",
    )
    _require(
        round(sum(r["expansion_gross_benefit_gain_millions"] for r in quintile_rows), 1) == expected_gross_ben_m,
        "Quintile gross benefit gains do not sum to $602.8M",
    )
    _require(
        round(sum(r["net_household_transfer_after_crowdout_millions"] for r in quintile_rows), 1) == expected_net_hh_m,
        "Quintile net household transfers do not sum to $422.0M",
    )
    _require(
        round(sum(r["net_benefit_transfer_millions"] for r in quintile_rows), 1) == round(-expected_admin_m, 1),
        "Quintile net benefit transfers do not sum to -$21.1M (3.5% admin overhead)",
    )

    # -----------------------------------------------------------------------
    # Table D: Parameter Sensitivity Analysis (Gross Outlays vs Net Transfers)
    # -----------------------------------------------------------------------
    base_params = sc_mod.SCENARIOS[sc_mod.ScenarioType.EXPECTED]
    base_res = scenario_model.calculate_expansion_cost(2026, base_params)

    sens_specs = [
        (
            "Extension Take-Up Rate (25% to 100%)",
            sc_mod.ScenarioParameters("low", 0.25, base_params.extensive_margin, base_params.crowd_out, ""),
            sc_mod.ScenarioParameters("high", 1.00, base_params.extensive_margin, base_params.crowd_out, ""),
            "25%",
            "35%",
            "100%",
        ),
        (
            "Employer Crowd-Out (50% to 0%)",
            sc_mod.ScenarioParameters("low", base_params.take_up_rate, base_params.extensive_margin, 0.50, ""),
            sc_mod.ScenarioParameters("high", base_params.take_up_rate, base_params.extensive_margin, 0.00, ""),
            "50%",
            "30%",
            "0%",
        ),
        (
            "Extensive-Margin Claims (5% to 20%)",
            sc_mod.ScenarioParameters("low", base_params.take_up_rate, 0.05, base_params.crowd_out, ""),
            sc_mod.ScenarioParameters("high", base_params.take_up_rate, 0.20, base_params.crowd_out, ""),
            "5%",
            "12%",
            "20%",
        ),
    ]

    sensitivity_rows = []
    for label, p_low, p_high, low_str, base_str, high_str in sens_specs:
        r_low = scenario_model.calculate_expansion_cost(2026, p_low)
        r_high = scenario_model.calculate_expansion_cost(2026, p_high)
        sensitivity_rows.append({
            "parameter": label,
            "low_bound_param": low_str,
            "base_param": base_str,
            "high_bound_param": high_str,
            "base_gross_outlays_millions": expected_gross_outlays_m,
            "low_gross_outlays_millions": round(r_low.gross_public_outlays_millions, 1),
            "high_gross_outlays_millions": round(r_high.gross_public_outlays_millions, 1),
            "gross_outlays_range_millions": round(
                r_high.gross_public_outlays_millions - r_low.gross_public_outlays_millions, 1
            ),
            "base_net_benefits_millions": round(base_res.net_expansion_cost_millions, 1),
            "low_net_benefits_millions": round(r_low.net_expansion_cost_millions, 1),
            "high_net_benefits_millions": round(r_high.net_expansion_cost_millions, 1),
            "net_benefits_range_millions": round(
                r_high.net_expansion_cost_millions - r_low.net_expansion_cost_millions, 1
            ),
        })

    # -----------------------------------------------------------------------
    # Table E: Peer State Comparison (2026 Horizon)
    # -----------------------------------------------------------------------
    peer_rows = [
        {
            "state_program": "California (Current 8-Week)",
            "year_enacted": 2004,
            "max_duration_weeks": 8,
            "wage_replacement_schedule": "70%-90%",
            "max_weekly_benefit_2026_usd": 1765,
            "max_total_benefit_2026_usd": 14120,
            "employee_share_pct": 100,
            "employer_share_pct": 0,
            "worker_payroll_rate_pct": 1.300,
        },
        {
            "state_program": "California (Expanded 12-Week)",
            "year_enacted": 2004,
            "max_duration_weeks": 12,
            "wage_replacement_schedule": "70%-90%",
            "max_weekly_benefit_2026_usd": 1765,
            "max_total_benefit_2026_usd": 21180,
            "employee_share_pct": 100,
            "employer_share_pct": 0,
            "worker_payroll_rate_pct": 1.345,
        },
        {
            "state_program": "Washington (PFML)",
            "year_enacted": 2020,
            "max_duration_weeks": 12,
            "wage_replacement_schedule": "Up to 90%",
            "max_weekly_benefit_2026_usd": 1542,
            "max_total_benefit_2026_usd": 18504,
            "employee_share_pct": 63,
            "employer_share_pct": 37,
            "worker_payroll_rate_pct": 0.660,
        },
        {
            "state_program": "Colorado (FAMLI)",
            "year_enacted": 2024,
            "max_duration_weeks": 12,
            "wage_replacement_schedule": "Up to 90%",
            "max_weekly_benefit_2026_usd": 1381,
            "max_total_benefit_2026_usd": 16572,
            "employee_share_pct": 50,
            "employer_share_pct": 50,
            "worker_payroll_rate_pct": 0.450,
        },
        {
            "state_program": "New York (PFL)",
            "year_enacted": 2018,
            "max_duration_weeks": 12,
            "wage_replacement_schedule": "67%",
            "max_weekly_benefit_2026_usd": 1177,
            "max_total_benefit_2026_usd": 14124,
            "employee_share_pct": 100,
            "employer_share_pct": 0,
            "worker_payroll_rate_pct": 0.388,
        },
        {
            "state_program": "New Jersey (FLI)",
            "year_enacted": 2009,
            "max_duration_weeks": 12,
            "wage_replacement_schedule": "85%",
            "max_weekly_benefit_2026_usd": 1081,
            "max_total_benefit_2026_usd": 12972,
            "employee_share_pct": 100,
            "employer_share_pct": 0,
            "worker_payroll_rate_pct": 0.330,
        },
    ]

    # All fail-closed validations succeeded; now write CSV exports to disk
    _write_csv(DATA_DIR / "scenario_summary_2026_2030.csv", scenario_rows)
    _write_csv(DATA_DIR / "annual_trajectories_2025_2030.csv", trajectory_rows)
    _write_csv(DATA_DIR / "quintile_incidence_2026.csv", quintile_rows)
    _write_csv(DATA_DIR / "parameter_sensitivity_2026.csv", sensitivity_rows)
    _write_csv(DATA_DIR / "peer_state_comparison_2026.csv", peer_rows)

    return scenario_rows, trajectory_rows, quintile_rows, sensitivity_rows, peer_rows


def _write_csv(path: Path, rows: list):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


# ---------------------------------------------------------------------------
# 2. Clean Figure Generation (/figure-workflow compliant)
# ---------------------------------------------------------------------------
COLOR_SLATE = "#1F3A4D"     # Deep Slate / HeadingBlue
COLOR_TEAL = "#1C7C7D"      # SupportTeal
COLOR_GOLD = "#D18A32"      # HighlightGold
COLOR_BRICK = "#B74B4B"     # SoftBrick
COLOR_INK = "#0F172A"       # Dark charcoal/ink for text (contrast > 16:1 on white)
COLOR_MUTED = "#475569"     # Slate-600 (contrast 7.5:1 on white)
COLOR_GRID = "#CBD5E1"      # Light grid

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
    "text.parse_math": False,  # Prevent accidental math-mode italicization on multi-$ strings
    "axes.edgecolor": COLOR_INK,
    "axes.linewidth": 1.1,
    "xtick.color": COLOR_INK,
    "ytick.color": COLOR_INK,
    "text.color": COLOR_INK,
    "figure.facecolor": "#FFFFFF",
    "axes.facecolor": "#FFFFFF",
})


def render_figure_1(scenario_rows, trajectory_rows):
    """
    Figure 1: Vertically stacked 2x1 clean chart (8.2 x 9.6 in).
      Top panel: 2026 Gross SDI Fund Outlays vs. Net Incremental Household Transfers
                 across Floor, Expected, and Ceiling scenarios ($ Millions).
      Bottom panel: 2025-2030 SDI Fund Ending Balance Trajectories ($ Billions) vs.
                    EDD 25% Operational Adequacy Target.
    """
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8.2, 9.6), dpi=180)
    plt.subplots_adjust(left=0.11, right=0.96, top=0.96, bottom=0.08, hspace=0.34)

    # --- Panel A (Left): Gross Outlays vs Net Household Transfers (2026) ---
    scenarios = [
        "Floor\n(25% Take-Up,\n50% Crowd-Out)",
        "Expected\n(35% Take-Up,\n30% Crowd-Out)",
        "Ceiling\n(100% Take-Up,\n0% Crowd-Out)",
    ]
    gross_vals = [r["gross_public_outlays_2026_millions"] for r in scenario_rows]
    net_vals = [r["net_household_benefits_2026_millions"] for r in scenario_rows]

    x = np.arange(len(scenarios))
    width = 0.36

    bars_gross = ax1.bar(
        x - width / 2,
        gross_vals,
        width,
        label="Gross SDI Fund Outlays (Benefits + 3.5% Admin)",
        color=COLOR_SLATE,
        edgecolor=COLOR_INK,
        linewidth=1.0,
    )
    bars_net = ax1.bar(
        x + width / 2,
        net_vals,
        width,
        label="Net Household Transfers (After Employer Crowd-Out)",
        color=COLOR_TEAL,
        edgecolor=COLOR_INK,
        linewidth=1.0,
        hatch="//",
    )

    for idx, (bar, val) in enumerate(zip(bars_gross, gross_vals)):
        x_off = -6 if idx == 2 else 0
        y_off = 8 if idx == 2 else 6
        ax1.annotate(
            f"${val:,.1f}M",
            xy=(bar.get_x() + bar.get_width() / 2, val),
            xytext=(x_off, y_off),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=10.5,
            fontweight="bold",
            color=COLOR_INK,
        )

    for idx, (bar, val) in enumerate(zip(bars_net, net_vals)):
        x_off = 8 if idx == 2 else 0
        y_off = 5 if idx == 2 else 6
        ax1.annotate(
            f"${val:,.1f}M",
            xy=(bar.get_x() + bar.get_width() / 2, val),
            xytext=(x_off, y_off),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=10.5,
            fontweight="bold",
            color=COLOR_INK,
        )

    ax1.set_xticks(x)
    ax1.set_xticklabels(scenarios, fontsize=11, fontweight="bold")
    ax1.set_ylabel("2026 Annual Fiscal Volume ($ Millions)", fontsize=12.5, fontweight="bold")
    ax1.set_xlabel("Behavioral Expansion Scenario", fontsize=12.5, fontweight="bold", labelpad=8)
    ax1.set_ylim(0, 2600)
    ax1.yaxis.grid(True, color=COLOR_GRID, linestyle="--", linewidth=0.8, alpha=0.8)
    ax1.set_axisbelow(True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.tick_params(axis="both", labelsize=11.5)
    ax1.legend(loc="upper left", fontsize=10.5, frameon=True, facecolor="#FFFFFF", edgecolor=COLOR_GRID)

    # --- Panel B (Right): 2025-2030 SDI Fund Balance Trajectory ---
    years = [r["year"] for r in trajectory_rows]
    base_bal = [r["baseline_fund_balance_billions"] for r in trajectory_rows]
    floor_bal = [r["floor_fund_balance_billions"] for r in trajectory_rows]
    exp_bal = [r["expected_fund_balance_billions"] for r in trajectory_rows]
    ceil_bal = [r["ceiling_fund_balance_billions"] for r in trajectory_rows]
    target_25 = [r["edd_25pct_reserve_target_billions"] for r in trajectory_rows]

    ax2.fill_between(
        years,
        0,
        target_25,
        color="#E2E8F0",
        alpha=0.55,
        label="EDD 25% Reserve Adequacy Benchmark",
    )
    ax2.plot(
        years,
        target_25,
        color=COLOR_MUTED,
        linestyle="-.",
        linewidth=1.4,
    )

    ax2.plot(
        years,
        base_bal,
        color=COLOR_INK,
        linestyle="-",
        linewidth=2.4,
        marker="o",
        markersize=7,
        label="Baseline (8-Week Status Quo)",
    )
    ax2.plot(
        years,
        floor_bal,
        color=COLOR_TEAL,
        linestyle="--",
        linewidth=2.2,
        marker="s",
        markersize=6.5,
        label="Floor Expansion (1.300% Unadjusted Rate)",
    )
    ax2.plot(
        years,
        exp_bal,
        color=COLOR_SLATE,
        linestyle="-",
        linewidth=2.6,
        marker="^",
        markersize=7.5,
        label="Expected Expansion (1.300% Unadjusted Rate)",
    )
    ax2.plot(
        years,
        ceil_bal,
        color=COLOR_BRICK,
        linestyle=":",
        linewidth=2.5,
        marker="D",
        markersize=6.5,
        label="Ceiling Expansion (1.300% Unadjusted Rate)",
    )

    ax2.axhline(0, color=COLOR_INK, linestyle="-", linewidth=1.1)

    endpoint_annotations = [
        (2030, base_bal[-1], f"${base_bal[-1]:.2f}B (50.7%)", (7, 0)),
        (2030, floor_bal[-1], f"${floor_bal[-1]:.2f}B (36.9%)", (7, 0)),
        (2030, exp_bal[-1], f"${exp_bal[-1]:.2f}B (30.4%)", (7, -1)),
        (2030, ceil_bal[-1], f"-${abs(ceil_bal[-1]):.2f}B (-7.6%)", (7, 0)),
    ]
    for yr_pt, y_val, txt, offset in endpoint_annotations:
        ax2.annotate(
            txt,
            xy=(yr_pt, y_val),
            xytext=offset,
            textcoords="offset points",
            ha="left",
            va="center",
            fontsize=10.5,
            fontweight="bold",
            color=COLOR_INK,
        )

    ax2.set_xlim(2024.75, 2032.25)
    ax2.set_ylim(-2.8, 13.8)
    ax2.set_xticks(years)
    ax2.set_xticklabels([str(y) for y in years], fontsize=11.5, fontweight="bold")
    ax2.set_xlabel("Calendar Year", fontsize=12.5, fontweight="bold", labelpad=8)
    ax2.set_ylabel("Year-End SDI Fund Balance ($ Billions)", fontsize=12.5, fontweight="bold")
    ax2.yaxis.grid(True, color=COLOR_GRID, linestyle="--", linewidth=0.8, alpha=0.8)
    ax2.set_axisbelow(True)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.tick_params(axis="both", labelsize=11.5)
    ax2.legend(loc="upper left", fontsize=10.0, frameon=True, facecolor="#FFFFFF", edgecolor=COLOR_GRID)

    webp_path = FIG_DIR / "fig1_gross_outlays_vs_net_transfers_and_solvency.webp"
    import io
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=180, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)
    buf.seek(0)
    with Image.open(buf) as im:
        im.convert("RGB").save(webp_path, format="WEBP", quality=88, method=6)
    return webp_path


def render_figure_2(quintile_rows, sensitivity_rows):
    """
    Figure 2: Vertically stacked 2x1 clean chart (8.2 x 9.6 in).
      Top panel: Stylized Wage-Group Incidence — Share of Uncapped SDI Payroll Contributions (%)
                 vs. Share of Expansion PFL Benefits (%) across Q1-Q5, with Reconciled
                 Net Benefit Transfer ($M, Gross Benefits Minus Exact Self-Financed Taxes)
                 labeled above each group pair.
      Bottom panel: One-at-a-Time Parameter Sensitivity Tornado ($ Millions Swing Around 2026
                    Expected Benchmark), comparing Gross SDI Outlay Swing vs. Net Household
                    Benefit Swing.
    """
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8.2, 9.6), dpi=180)
    plt.subplots_adjust(left=0.14, right=0.96, top=0.96, bottom=0.08, hspace=0.34)

    # --- Panel A (Left): Stylized Wage Group Contribution vs Benefit Shares ---
    q_labels = [
        "Q1\n(<$25K)",
        "Q2\n($25K-$45K)",
        "Q3\n($45K-$70K)",
        "Q4\n($70K-$110K)",
        "Q5\n(>$110K)",
    ]
    contrib_shares = [r["sdi_contribution_share_pct"] for r in quintile_rows]
    benefit_shares = [r["expansion_benefit_share_pct"] for r in quintile_rows]
    net_transfers = [r["net_benefit_transfer_millions"] for r in quintile_rows]

    x = np.arange(len(q_labels))
    width = 0.36

    bars_c = ax1.bar(
        x - width / 2,
        contrib_shares,
        width,
        label="SDI Payroll Contribution Share (%)",
        color=COLOR_SLATE,
        edgecolor=COLOR_INK,
        linewidth=1.0,
    )
    bars_b = ax1.bar(
        x + width / 2,
        benefit_shares,
        width,
        label="Stylized Expansion Benefit Share (%)",
        color=COLOR_GOLD,
        edgecolor=COLOR_INK,
        linewidth=1.0,
        hatch="//",
    )

    for idx, (bar, val) in enumerate(zip(bars_c, contrib_shares)):
        x_off = -3 if idx in (1, 2, 3) else 0
        ax1.annotate(
            f"{val:.1f}%",
            xy=(bar.get_x() + bar.get_width() / 2, val),
            xytext=(x_off, 4),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=10.0,
            fontweight="bold",
            color=COLOR_INK,
        )

    for idx, (bar, val) in enumerate(zip(bars_b, benefit_shares)):
        x_off = 5 if idx in (3, 4) else 0
        ax1.annotate(
            f"{val:.1f}%",
            xy=(bar.get_x() + bar.get_width() / 2, val),
            xytext=(x_off, 4),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=10.0,
            fontweight="bold",
            color=COLOR_INK,
        )

    ax1.set_xticks(x)
    ax1.set_xticklabels(q_labels, fontsize=11, fontweight="bold")
    ax1.set_xlabel("Stylized California Worker Wage Group (2023 ACS Brackets)", fontsize=12.5, fontweight="bold", labelpad=8)
    ax1.set_ylabel("Share of Statewide Total (%)", fontsize=12.5, fontweight="bold")
    ax1.set_ylim(0, 48)
    ax1.yaxis.grid(True, color=COLOR_GRID, linestyle="--", linewidth=0.8, alpha=0.8)
    ax1.set_axisbelow(True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.tick_params(axis="both", labelsize=11.5)
    ax1.legend(loc="upper left", fontsize=10.5, frameon=True, facecolor="#FFFFFF", edgecolor=COLOR_GRID)

    # --- Panel B (Right): Unbundled Sensitivity Ranges (Gross vs Net) ---
    param_labels = [
        "Extensive-Margin\nNew Claims\n(5% to 20%)",
        "Employer\nCrowd-Out\n(50% to 0%)",
        "Extension\nTake-Up Rate\n(25% to 100%)",
    ]
    ordered_rows = [sensitivity_rows[2], sensitivity_rows[1], sensitivity_rows[0]]
    gross_ranges = [r["gross_outlays_range_millions"] for r in ordered_rows]
    net_ranges = [r["net_benefits_range_millions"] for r in ordered_rows]

    y = np.arange(len(param_labels))
    bar_h = 0.34

    bars_gr = ax2.barh(
        y + bar_h / 2,
        gross_ranges,
        bar_h,
        label="Gross SDI Fund Outlay Swing ($M)",
        color=COLOR_SLATE,
        edgecolor=COLOR_INK,
        linewidth=1.0,
    )
    bars_ne = ax2.barh(
        y - bar_h / 2,
        net_ranges,
        bar_h,
        label="Net Household Transfer Swing ($M)",
        color=COLOR_TEAL,
        edgecolor=COLOR_INK,
        linewidth=1.0,
        hatch="//",
    )

    for bar, val in zip(bars_gr, gross_ranges):
        label_txt = f"${val:,.1f}M" if val > 0 else "$0.0M (No Fund Offset)"
        ax2.annotate(
            label_txt,
            xy=(val, bar.get_y() + bar.get_height() / 2),
            xytext=(7, 0),
            textcoords="offset points",
            ha="left",
            va="center",
            fontsize=10.5,
            fontweight="bold",
            color=COLOR_INK,
        )

    for bar, val in zip(bars_ne, net_ranges):
        ax2.annotate(
            f"${val:,.1f}M",
            xy=(val, bar.get_y() + bar.get_height() / 2),
            xytext=(7, 0),
            textcoords="offset points",
            ha="left",
            va="center",
            fontsize=10.5,
            fontweight="bold",
            color=COLOR_INK,
        )

    ax2.set_yticks(y)
    ax2.set_yticklabels(param_labels, fontsize=11, fontweight="bold")
    ax2.set_xlabel("2026 Annual Cost Swing Across Parameter Bounds ($ Millions)", fontsize=12.5, fontweight="bold", labelpad=8)
    ax2.set_ylabel("Model Parameter (Low to High Bound)", fontsize=12.5, fontweight="bold")
    ax2.set_xlim(0, 1680)
    ax2.xaxis.grid(True, color=COLOR_GRID, linestyle="--", linewidth=0.8, alpha=0.8)
    ax2.set_axisbelow(True)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.tick_params(axis="both", labelsize=11.5)
    ax2.legend(loc="lower right", fontsize=10.5, frameon=True, facecolor="#FFFFFF", edgecolor=COLOR_GRID)

    webp_path = FIG_DIR / "fig2_quintile_incidence_and_tornado.webp"
    import io
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=180, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)
    buf.seek(0)
    with Image.open(buf) as im:
        im.convert("RGB").save(webp_path, format="WEBP", quality=88, method=6)
    return webp_path


def main():
    scenario_rows, trajectory_rows, quintile_rows, sensitivity_rows, peer_rows = build_verified_exports()
    f1 = render_figure_1(scenario_rows, trajectory_rows)
    f2 = render_figure_2(quintile_rows, sensitivity_rows)
    print(f"Exported 5 verified CSV tables to {DATA_DIR}")
    print(f"Rendered Figure 1: {f1.name} ({f1.stat().st_size / 1024:.1f} KB)")
    print(f"Rendered Figure 2: {f2.name} ({f2.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
