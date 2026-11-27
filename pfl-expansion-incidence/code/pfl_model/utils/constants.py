"""
Policy parameters and constants for CA PFL expansion cost simulation.

All parameters are sourced from official EDD publications and peer-reviewed literature.
Last updated: 2025-01-31

Primary Sources:
- EDD DI Fund Forecast (Jan 2026): Table 1 (fund balance), Table 3 (PFL claims/benefits)
  https://edd.ca.gov/siteassets/files/unemployment/pdf/january-2026-di-fund-forecast.pdf
- EDD Quick Stats - PFL Average Weekly Benefit Amount
  https://edd.ca.gov/siteassets/files/about_edd/quick-stats/qspfl_avg_wba.pdf
- EDD Contribution Rates
  https://edd.ca.gov/en/disability/Contribution_Rates_and_Benefit_Amounts/

Academic Sources for Behavioral Parameters:
- Bana, Bedard, & Rossin-Slater (2020) - Duration elasticity
- Basso & Pihl (2019) - Take-up rates by income
- Stanczyk (2019) - Poverty effects
"""

from dataclasses import dataclass
from typing import Dict

# =============================================================================
# POLICY STRUCTURE
# =============================================================================

# Leave Duration (weeks)
CURRENT_DURATION_WEEKS: int = 8
PROPOSED_DURATION_WEEKS: int = 12
ADDITIONAL_WEEKS: int = PROPOSED_DURATION_WEEKS - CURRENT_DURATION_WEEKS

# =============================================================================
# BENEFIT PARAMETERS BY YEAR
# =============================================================================

@dataclass(frozen=True)
class BenefitParameters:
    """Annual benefit parameters for CA PFL."""
    year: int
    max_weekly_benefit: float
    wage_replacement_low: float  # For earners < threshold
    wage_replacement_high: float  # For earners >= threshold
    saww_threshold_annual: float  # 70% of state average weekly wage (annualized)
    sdi_contribution_rate: float
    taxable_wage_ceiling: float | None  # None = no ceiling (post SB-951)


BENEFIT_PARAMS: Dict[int, BenefitParameters] = {
    2024: BenefitParameters(
        year=2024,
        max_weekly_benefit=1620,
        wage_replacement_low=0.70,
        wage_replacement_high=0.60,
        saww_threshold_annual=60000,
        sdi_contribution_rate=0.011,
        taxable_wage_ceiling=None,
    ),
    2025: BenefitParameters(
        year=2025,
        max_weekly_benefit=1681,
        wage_replacement_low=0.90,  # SB 951 increase effective Jan 1, 2025
        wage_replacement_high=0.70,
        saww_threshold_annual=63000,
        sdi_contribution_rate=0.012,
        taxable_wage_ceiling=None,
    ),
    2026: BenefitParameters(
        year=2026,
        max_weekly_benefit=1765,  # EDD 2026 (confirmed)
        wage_replacement_low=0.90,
        wage_replacement_high=0.70,
        saww_threshold_annual=66000,
        sdi_contribution_rate=0.013,  # 1.3% (confirmed, no wage cap)
        taxable_wage_ceiling=None,
    ),
    2027: BenefitParameters(
        year=2027,
        max_weekly_benefit=1791,  # EDD projected 2027
        wage_replacement_low=0.90,
        wage_replacement_high=0.70,
        saww_threshold_annual=68000,  # Projected
        sdi_contribution_rate=0.014,  # 1.4% projected 2027
        taxable_wage_ceiling=None,
    ),
}

# =============================================================================
# BEHAVIORAL PARAMETERS (Revised 2026-02-03)
# =============================================================================

# Extension take-up rate: Of current PFL claimants, what fraction would use the
# additional 4 weeks if available? This is DIFFERENT from overall program take-up
# (which Bana et al. 2018 found to be 12-26% of eligible workers by wage quartile).
# Dahl et al. 2016 (Norway) found "near complete" usage of extended leave duration.
TAKE_UP_RATE_LOW: float = 0.25      # Conservative: 1 in 4 claimants use extra weeks
TAKE_UP_RATE_CENTRAL: float = 0.35  # Moderate behavioral response
TAKE_UP_RATE_HIGH: float = 1.00     # Ceiling: all claimants use full extension

# Extensive margin: Additional claims from workers who wouldn't claim under 8 weeks
# Revised down from [5%, 15%, 25%] to [5%, 12%, 20%] given weak empirical support
EXTENSIVE_MARGIN_LOW: float = 0.05      # Minimal response
EXTENSIVE_MARGIN_CENTRAL: float = 0.12  # Moderate (revised from 0.15)
EXTENSIVE_MARGIN_HIGH: float = 0.20     # Upper bound (revised from 0.25)

# Employer crowd-out: Share of expansion benefits that substitute for employer leave
# Based on DOL FMLA survey: 66.2% of leave-takers receive employer payment
CROWD_OUT_NONE: float = 0.00   # No substitution (gross = net)
CROWD_OUT_MODERATE: float = 0.30  # Partial substitution
CROWD_OUT_HIGH: float = 0.50   # Significant substitution

# Duration take-up: What fraction of available 12 weeks do claimants use?
DURATION_TAKE_UP_RATE: float = 0.92  # ~11 weeks of 12 (based on current 7.2/8 = 90%)

# =============================================================================
# CLAIM TYPE BREAKDOWN
# =============================================================================

# Share of PFL claims by type (2023 data)
CLAIM_TYPE_SHARES: Dict[str, float] = {
    "bonding": 0.89,
    "care": 0.10,
    "military": 0.01,
}

# Average duration by claim type (weeks)
AVG_DURATION_BY_TYPE: Dict[str, float] = {
    "bonding": 7.2,  # Most take close to full 8 weeks
    "care": 5.8,
    "military": 4.5,
}

# =============================================================================
# SDI FUND PARAMETERS (Verified from EDD DI Fund Forecast May 2026)
# =============================================================================

# Fund balance ($ billions) - from May 2026 DI Fund Forecast, Table 1
SDI_FUND_BALANCE_2024: float = 2.841   # End of 2024 actual ($2,841.2M)
SDI_FUND_BALANCE_2025: float = 3.011   # End of 2025 actual ($3,011.3M)
SDI_FUND_BALANCE_2026: float = 3.484   # End of 2026 forecast ($3,483.9M)
SDI_FUND_BALANCE_2027: float = 5.091   # End of 2027 forecast ($5,090.8M)

# Total SDI disbursements ($ billions) - from May 2026 DI Fund Forecast, Table 1
SDI_TOTAL_DISBURSEMENTS_2024: float = 12.393
SDI_TOTAL_DISBURSEMENTS_2025: float = 15.892
SDI_TOTAL_DISBURSEMENTS_2026: float = 17.527
SDI_TOTAL_DISBURSEMENTS_2027: float = 18.569

# PFL net benefit expenditure ($ billions) - from May 2026 DI Fund Forecast, Table 3
PFL_EXPENDITURE_2024: float = 1.856
PFL_EXPENDITURE_2025: float = 2.441
PFL_EXPENDITURE_2026: float = 2.690
PFL_EXPENDITURE_2027: float = 2.807

# PFL share of total SDI net benefits (May 2026 forecast)
# $2.69B PFL / $16.99B total SDI net benefits = 15.8%
PFL_SHARE_OF_SDI: float = 0.158

# Annual PFL claims ("First Claims Paid")
# 2024-2025 actuals; 2026-2027 forecast from May 2026 DI Fund Forecast Table 3
PFL_CLAIMS_2024: int = 280_707  # Actual
PFL_CLAIMS_2025: int = 325_055  # Actual (EDD monthly data sum = 325,055)
PFL_CLAIMS_2026: int = 330_000  # Forecast (May 2026 Table 3)
PFL_CLAIMS_2027: int = 335_000  # Forecast (May 2026 Table 3)

# Average weekly benefit amount ($)
# 2024-2025 actuals; 2026-2027 forecast from May 2026 DI Fund Forecast Table 3
AVG_WEEKLY_BENEFIT_2024: float = 935.0   # Actual
AVG_WEEKLY_BENEFIT_2025: float = 1090.0  # Actual
AVG_WEEKLY_BENEFIT_2026: float = 1165.0  # Forecast (May 2026 Table 3)
AVG_WEEKLY_BENEFIT_2027: float = 1200.0  # Forecast (May 2026 Table 3)

# State Plan Taxable Wages ($ billions) - from May 2026 DI Fund Forecast, Table 2
TAXABLE_WAGES_2025: float = 1291.5
TAXABLE_WAGES_2026: float = 1371.5
TAXABLE_WAGES_2027: float = 1426.3

# Reserve Adequacy Benchmarks (California Unemployment Insurance Code §984 formula guidelines)
# NOTE: EDD defines 25% to 50% of annual disbursements as an "adequate reserve rate" target range,
# NOT a statutory minimum or mandatory floor. EDD's baseline forecast projects reserve ratios of
# 18.9% (2025) and 19.9% (2026) before rebounding to 27.4% (2027).
RESERVE_ADEQUACY_LOW: float = 0.25   # Lower bound of EDD adequate reserve rate target
RESERVE_ADEQUACY_HIGH: float = 0.50  # Upper bound of EDD adequate reserve rate target

# =============================================================================
# PROJECTION PARAMETERS
# =============================================================================

# Covered employment growth rate (annual)
EMPLOYMENT_GROWTH_RATE: float = 0.01

# Wage growth rate (annual, nominal)
WAGE_GROWTH_RATE: float = 0.03

# Claims growth rate (baseline, annual)
CLAIMS_GROWTH_RATE_BASELINE: float = 0.02

# =============================================================================
# STATE COMPARISON DATA
# =============================================================================

@dataclass(frozen=True)
class StateProgram:
    """Paid family leave program parameters by state."""
    state: str
    duration_weeks: int
    wage_replacement_rate: float
    max_weekly_benefit_2025: float
    year_enacted: int


STATE_PROGRAMS: Dict[str, StateProgram] = {
    "CA": StateProgram("California", 8, 0.80, 1681, 2004),  # 0.80 = average of 70-90%
    "NJ": StateProgram("New Jersey", 12, 0.85, 860, 2020),  # Max increased $650->$860 in 2020
    "NY": StateProgram("New York", 12, 0.67, 1151, 2018),
    "WA": StateProgram("Washington", 12, 0.90, 1456, 2020),
    "CO": StateProgram("Colorado", 12, 0.90, 1100, 2024),
}

# =============================================================================
# INCOME DISTRIBUTION PARAMETERS
# =============================================================================

# California wage quintile thresholds (annual, 2023 ACS)
WAGE_QUINTILES: Dict[str, tuple[float, float]] = {
    "Q1": (0, 25000),
    "Q2": (25001, 45000),
    "Q3": (45001, 70000),
    "Q4": (70001, 110000),
    "Q5": (110001, float("inf")),
}

# PFL usage rates by quintile (current program)
# Lower quintiles underutilize despite higher replacement rate
USAGE_RATE_BY_QUINTILE: Dict[str, float] = {
    "Q1": 0.14,  # 14% of contributions, 14% of usage
    "Q2": 0.18,
    "Q3": 0.22,
    "Q4": 0.24,
    "Q5": 0.22,
}
