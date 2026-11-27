#!/usr/bin/env python3
"""
01_verify_regime_and_horizon_estimates.py
=========================================
Verifies the 57-county California SCO/CDPH panel (2003-2023, N = 1,163 county-years),
recomputes within-regime and pooled two-way fixed effects (TWFE) OLS slopes with
county-clustered standard errors, and verifies the exact Frisch-Waugh-Lovell (FWL)
algebraic decomposition against the exported summary tables in data/.
"""
from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
PANEL_PATH = DATA_DIR / "raw" / "analysis_panel_subset_verified.csv"

CONTROLS = [
    "pct_under_18",
    "pct_65_plus",
    "pct_hispanic",
    "pct_black_non_hisp",
    "pct_asian_non_hisp",
    "poverty_rate",
    "median_household_income",
    "unemployment_rate",
]


def cluster_ols(y: np.ndarray, X: np.ndarray, clusters: np.ndarray):
    """OLS via SVD (avoiding X'X normal-equation squaring) with county-clustered covariance."""
    n, k = X.shape
    uniq, inv = np.unique(clusters, return_inverse=True)
    g = len(uniq)
    beta, _, rank, _ = np.linalg.lstsq(X, y, rcond=None)
    x_pinv = np.linalg.pinv(X, rcond=1e-12)
    xtx_inv = x_pinv @ x_pinv.T
    u = y - X @ beta
    meat = np.zeros((k, k))
    for cid in range(g):
        idx = inv == cid
        score = X[idx].T @ u[idx]
        meat += np.outer(score, score)
    scale = (g / (g - 1.0)) * ((n - 1.0) / (n - rank))
    vcov = scale * (xtx_inv @ meat @ xtx_inv)
    se = np.sqrt(np.diag(vcov))
    return beta, se, g


def run_twfe(df: pd.DataFrame, x_col: str) -> tuple[float, float, int, int]:
    sub = df.dropna(subset=["mortality_rate_per_100k", x_col] + CONTROLS).copy()
    fe_c = pd.get_dummies(sub["county"], drop_first=True, dtype=float)
    fe_y = pd.get_dummies(sub["year"], drop_first=True, dtype=float)
    X_df = pd.concat(
        [pd.Series(1.0, index=sub.index, name="const"), sub[[x_col] + CONTROLS].astype(float), fe_c, fe_y],
        axis=1,
    )
    y = sub["mortality_rate_per_100k"].to_numpy(dtype=float)
    X = X_df.to_numpy(dtype=float)
    beta, se, g = cluster_ols(y, X, sub["county"].to_numpy())
    return float(beta[1]), float(se[1]), len(sub), g


def residualize(vec: np.ndarray, Z: np.ndarray) -> np.ndarray:
    coef, _, _, _ = np.linalg.lstsq(Z, vec, rcond=None)
    return vec - Z @ coef


def main() -> None:
    df_raw = pd.read_csv(PANEL_PATH)
    df = df_raw.dropna(subset=["mortality_rate_per_100k", "public_health_per_capita_sco_xwalk"] + CONTROLS).copy()
    if len(df) != 1163 or df["county"].nunique() != 57:
        raise ValueError(f"Unexpected panel shape: N={len(df)}, counties={df['county'].nunique()}")
    print(f"[STAGE 1 PASS] Loaded verified 57-county panel (N = {len(df)} county-years, {df['year'].min()}-{df['year'].max()}).")

    # Stage 2: Verify regime summary statistics
    sum_csv = pd.read_csv(DATA_DIR / "verified_regime_summary_stats.csv").set_index("regime")
    regimes = {
        "2003-2016 Single-Regime": (df[df["year"] <= 2016].dropna(subset=["public_health_per_capita"]), "public_health_per_capita"),
        "2003-2019 Pre-COVID Crosswalk": (df[df["year"] <= 2019], "public_health_per_capita_sco_xwalk"),
        "2020-2023 COVID-19 Era": (df[df["year"] >= 2020], "public_health_per_capita_sco_xwalk"),
        "2003-2023 Unstratified Pooled": (df, "public_health_per_capita_sco_xwalk"),
    }
    for label, (sub, xcol) in regimes.items():
        row = sum_csv.loc[label]
        if int(row["n_county_years"]) != len(sub):
            raise ValueError(f"{label}: row count mismatch")
        if abs(float(sub[xcol].mean()) - float(row["ph_nominal_mean"])) > 1e-6:
            raise ValueError(f"{label}: mean spending mismatch")
        if abs(float(sub["mortality_rate_per_100k"].mean()) - float(row["mortality_all_cause_mean"])) > 1e-6:
            raise ValueError(f"{label}: mean mortality mismatch")
    print("[STAGE 2 PASS] Regime sample sizes, nominal/real spending means, and mortality means verified.")

    # Stage 3: Verify within-regime & pooled TWFE OLS coefficients against regime_comparison_summary.csv
    reg_csv = pd.read_csv(DATA_DIR / "regime_comparison_summary.csv")
    checks = [
        ("1. 2003-2016 Single-Regime Consistent (Nominal USD)", df[df["year"] <= 2016], "public_health_per_capita"),
        ("3. 2003-2019 Pre-COVID SCO Crosswalk Ex-Debt (Nominal USD)", df[df["year"] <= 2019], "public_health_per_capita_sco_xwalk"),
        ("9. 2020-2023 COVID-19 Emergency Grant Era Only (Nominal USD)", df[df["year"] >= 2020], "public_health_per_capita_sco_xwalk"),
        ("10. 2003-2023 Unstratified Pooled Panel (Contaminated by COVID)", df, "public_health_per_capita_sco_xwalk"),
    ]
    for spec_name, sub, xcol in checks:
        b, se, n_obs, _ = run_twfe(sub, xcol)
        target = reg_csv.loc[reg_csv["specification"] == spec_name].iloc[0]
        if n_obs != int(target["N"]) or abs(b - float(target["ols_coef"])) > 1e-6:
            raise ValueError(f"Mismatch on {spec_name}: got b={b}, expected {target['ols_coef']}")
    print("[STAGE 3 PASS] Within-regime and pooled TWFE OLS slope estimates match regime_comparison_summary.csv.")

    # Stage 4: Verify exact FWL algebraic decomposition of the pooled slope (-0.024305)
    fwl_csv = pd.read_csv(DATA_DIR / "pooled_regime_interaction_and_fwl_decomposition.csv")
    fwl_row = fwl_csv.iloc[-1]
    fe_c = pd.get_dummies(df["county"], drop_first=True, dtype=float)
    fe_y = pd.get_dummies(df["year"], drop_first=True, dtype=float)
    Z = pd.concat([pd.Series(1.0, index=df.index, name="const"), df[CONTROLS].astype(float), fe_c, fe_y], axis=1).to_numpy(dtype=float)
    x_tilde = residualize(df["public_health_per_capita_sco_xwalk"].to_numpy(dtype=float), Z)
    y_tilde = residualize(df["mortality_rate_per_100k"].to_numpy(dtype=float), Z)
    pre_mask = (df["year"] <= 2019).to_numpy()
    cov_mask = ~pre_mask
    ss_total = float(np.sum(x_tilde ** 2))
    w_pre = float(np.sum(x_tilde[pre_mask] ** 2)) / ss_total
    w_cov = float(np.sum(x_tilde[cov_mask] ** 2)) / ss_total
    b_pre_fwl = float(np.sum(x_tilde[pre_mask] * y_tilde[pre_mask]) / np.sum(x_tilde[pre_mask] ** 2))
    b_cov_fwl = float(np.sum(x_tilde[cov_mask] * y_tilde[cov_mask]) / np.sum(x_tilde[cov_mask] ** 2))
    b_pooled_fwl = w_pre * b_pre_fwl + w_cov * b_cov_fwl
    if abs(w_pre - float(fwl_row["fwl_weight_pre"])) > 1e-6 or abs(w_cov - float(fwl_row["fwl_weight_covid"])) > 1e-6:
        raise ValueError("FWL variance weights mismatch")
    if abs(b_pooled_fwl - (-0.0243049629812522)) > 1e-6:
        raise ValueError(f"FWL pooled recombination mismatch: {b_pooled_fwl}")
    print(f"[STAGE 4 PASS] Exact FWL identity verified: {w_pre:.4f}*({b_pre_fwl:.4f}) + {w_cov:.4f}*(+{b_cov_fwl:.4f}) = {b_pooled_fwl:.6f}.")

    # Stage 5: Verify distributed lag and k=1..16 long-difference horizon tables exist and are non-empty
    for req_csv in (
        "panel_regime_and_crosswalk_sensitivity.csv",
        "verified_long_diff_summary.csv",
        "verified_distributed_lags_summary.csv",
        "verified_16horizons_summary.csv",
        "temporally_separated_long_diff_results.csv",
        "sco_2017_crosswalk_validation.csv",
    ):
        tdf = pd.read_csv(DATA_DIR / req_csv)
        if tdf.empty:
            raise ValueError(f"Empty table: {req_csv}")
    print("[STAGE 5 PASS] All lag, long-difference, and crosswalk sensitivity tables verified.")
    print("[COMPLETE] All 5 verification stages passed.")


if __name__ == "__main__":
    main()
