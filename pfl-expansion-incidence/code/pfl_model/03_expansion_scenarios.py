"""
Expansion Scenario Cost Model for California Paid Family Leave.

This module models the cost of expanding CA PFL from 8 to 12 weeks
under three scenarios: Floor, Expected, and Ceiling.

Author: V. Cholette
Last updated: 2026-01-31
"""

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Tuple

import matplotlib.pyplot as plt
import numpy as np

# Import verified parameters
from utils.constants import (
    CURRENT_DURATION_WEEKS,
    PROPOSED_DURATION_WEEKS,
    ADDITIONAL_WEEKS,
    PFL_CLAIMS_2025,
    PFL_CLAIMS_2026,
    PFL_CLAIMS_2027,
    AVG_WEEKLY_BENEFIT_2025,
    AVG_WEEKLY_BENEFIT_2026,
    AVG_WEEKLY_BENEFIT_2027,
    WAGE_GROWTH_RATE,
    CLAIMS_GROWTH_RATE_BASELINE,
    TAKE_UP_RATE_LOW,
    TAKE_UP_RATE_CENTRAL,
    TAKE_UP_RATE_HIGH,
    EXTENSIVE_MARGIN_LOW,
    EXTENSIVE_MARGIN_CENTRAL,
    EXTENSIVE_MARGIN_HIGH,
    CROWD_OUT_NONE,
    CROWD_OUT_MODERATE,
    CROWD_OUT_HIGH,
    DURATION_TAKE_UP_RATE,
)

# Import baseline model for comparison
from utils.constants import (
    SDI_FUND_BALANCE_2025,
    SDI_FUND_BALANCE_2026,
    SDI_FUND_BALANCE_2027,
)

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)


class ScenarioType(Enum):
    """Enumeration of cost projection scenarios."""
    FLOOR = "floor"
    EXPECTED = "expected"
    CEILING = "ceiling"


@dataclass(frozen=True)
class ScenarioParameters:
    """Parameters defining a cost scenario."""
    name: str
    take_up_rate: float      # Fraction of claimants using additional weeks
    extensive_margin: float  # Additional claims from new filers (%)
    crowd_out: float         # Employer benefit substitution (%)
    description: str

    def __str__(self) -> str:
        return (f"{self.name}: take-up={self.take_up_rate:.0%}, "
                f"extensive={self.extensive_margin:.0%}, "
                f"crowd-out={self.crowd_out:.0%}")


# Define the three scenarios per implementation plan
SCENARIOS: Dict[ScenarioType, ScenarioParameters] = {
    ScenarioType.FLOOR: ScenarioParameters(
        name="Floor",
        take_up_rate=TAKE_UP_RATE_LOW,          # 25%
        extensive_margin=EXTENSIVE_MARGIN_LOW,   # 5%
        crowd_out=CROWD_OUT_HIGH,                # 50%
        description="Minimal behavioral response, high employer substitution"
    ),
    ScenarioType.EXPECTED: ScenarioParameters(
        name="Expected",
        take_up_rate=TAKE_UP_RATE_CENTRAL,       # 35%
        extensive_margin=EXTENSIVE_MARGIN_CENTRAL,  # 12%
        crowd_out=CROWD_OUT_MODERATE,            # 30%
        description="Moderate demand, partial crowd-out"
    ),
    ScenarioType.CEILING: ScenarioParameters(
        name="Ceiling",
        take_up_rate=TAKE_UP_RATE_HIGH,          # 100%
        extensive_margin=EXTENSIVE_MARGIN_HIGH,  # 20%
        crowd_out=CROWD_OUT_NONE,                # 0%
        description="Maximum fiscal exposure"
    ),
}


@dataclass
class ExpansionYearResult:
    """Results for a single year's expansion cost calculation."""
    year: int
    scenario: str
    baseline_claims: int
    expanded_claims: int  # After extensive margin
    additional_weeks: float
    avg_weekly_benefit: float
    gross_expansion_cost_millions: float       # Gross benefits paid by EDD
    gross_admin_cost_millions: float           # Admin expenses on gross benefits
    gross_public_outlays_millions: float       # Total fiscal outlays from DI Fund (benefits + admin)
    crowd_out_reduction_millions: float        # Employer-paid benefits substituted
    net_expansion_cost_millions: float         # Net new benefits received by workers
    admin_cost_millions: float                 # Admin cost associated with net transfers
    total_expansion_cost_millions: float       # State fiscal liability (gross public outlays)
    modeled_extension_claim_equivalents: float = 0.0  # expanded_claims * take_up_rate (4-week claim-equivalents)
    omitted_entrant_weeks_1_to_8_outlays_subset_millions: float = 0.0  # Weeks 1-8 outlays if extension-using entrants are zero-week non-filers (8 wks)
    omitted_entrant_weeks_1_to_8_outlays_all_millions: float = 0.0     # Weeks 1-8 outlays if all extensive-margin entrants draw 7.3 baseline weeks

    @property
    def total_expansion_cost_billions(self) -> float:
        """Total public fiscal liability in billions (gross outlays)."""
        return self.total_expansion_cost_millions / 1000

    @property
    def gross_public_outlays_billions(self) -> float:
        """Gross public outlays from the DI Fund in billions."""
        return self.gross_public_outlays_millions / 1000

    @property
    def net_incremental_benefits_billions(self) -> float:
        """Net incremental benefits delivered to households in billions."""
        return self.net_expansion_cost_millions / 1000


@dataclass
class ScenarioProjection:
    """Multi-year projection for a scenario."""
    scenario_type: ScenarioType
    parameters: ScenarioParameters
    years: List[ExpansionYearResult] = field(default_factory=list)

    @property
    def total_cost_billions(self) -> float:
        """Total 6-year public outlays in billions."""
        return sum(y.total_expansion_cost_billions for y in self.years)

    @property
    def gross_outlays_billions(self) -> float:
        """Total 6-year gross public outlays in billions."""
        return sum(y.gross_public_outlays_billions for y in self.years)

    @property
    def net_benefits_billions(self) -> float:
        """Total 6-year net household benefits in billions."""
        return sum(y.net_incremental_benefits_billions for y in self.years)

    def cost_by_year(self) -> Dict[int, float]:
        return {y.year: y.total_expansion_cost_billions for y in self.years}


@dataclass
class SensitivityResult:
    """Result of parameter sensitivity analysis."""
    parameter_name: str
    base_value: float
    low_value: float
    high_value: float
    base_cost_billions: float
    low_cost_billions: float
    high_cost_billions: float

    @property
    def cost_range_billions(self) -> float:
        return self.high_cost_billions - self.low_cost_billions

    @property
    def low_swing(self) -> float:
        """Cost change from base when parameter is low."""
        return self.low_cost_billions - self.base_cost_billions

    @property
    def high_swing(self) -> float:
        """Cost change from base when parameter is high."""
        return self.high_cost_billions - self.base_cost_billions


class ExpansionCostModel:
    """
    Models the cost of expanding CA PFL from 8 to 12 weeks.

    The model calculates:
    1. Intensive margin: Current claimants using additional weeks
    2. Extensive margin: New claimants induced by longer leave
    3. Crowd-out: Reduction from employer benefit substitution

    Formula:
        Gross Cost = (Baseline Claims × (1 + Extensive Margin))
                     × Additional Weeks × AWB × Take-up Rate
        Admin Cost = Gross Cost × Admin Rate
        Total Gross Public Outlay = Gross Cost + Admin Cost
        Net Incremental Benefit = Gross Cost × (1 - Crowd-out)

    Note:
        State DI Fund solvency and statutory contribution rates depend on
        Total Gross Public Outlay (because EDD pays statutory benefits regardless
        of private employer top-up policies, unless an employer operates an
        EDD-approved Voluntary Plan). Crowd-out reduces Net Incremental Benefit
        (benefits net of assumed employer payment substitution), not state
        DI Fund disbursements.
    """

    # Administrative costs as share of benefits
    ADMIN_COST_RATE: float = 0.035

    def __init__(self):
        """Initialize model with baseline data."""
        # Claims projections by year
        self.claims_by_year: Dict[int, int] = {
            2025: PFL_CLAIMS_2025,
            2026: PFL_CLAIMS_2026,
            2027: PFL_CLAIMS_2027,
        }

        # AWB projections by year
        self.awb_by_year: Dict[int, float] = {
            2025: AVG_WEEKLY_BENEFIT_2025,
            2026: AVG_WEEKLY_BENEFIT_2026,
            2027: AVG_WEEKLY_BENEFIT_2027,
        }

        # Fund balance for context
        self.fund_balance_by_year: Dict[int, float] = {
            2025: SDI_FUND_BALANCE_2025,
            2026: SDI_FUND_BALANCE_2026,
            2027: SDI_FUND_BALANCE_2027,
        }

    def _get_claims(self, year: int) -> int:
        """Get or project claims for a given year."""
        if year in self.claims_by_year:
            return self.claims_by_year[year]
        # Project from last known year
        base_year = max(self.claims_by_year.keys())
        years_forward = year - base_year
        return int(self.claims_by_year[base_year] *
                   (1 + CLAIMS_GROWTH_RATE_BASELINE) ** years_forward)

    def _get_awb(self, year: int) -> float:
        """Get or project AWB for a given year."""
        if year in self.awb_by_year:
            return self.awb_by_year[year]
        # Project from last known year
        base_year = max(self.awb_by_year.keys())
        years_forward = year - base_year
        return self.awb_by_year[base_year] * (1 + WAGE_GROWTH_RATE) ** years_forward

    def calculate_expansion_cost(
        self,
        year: int,
        params: ScenarioParameters
    ) -> ExpansionYearResult:
        """
        Calculate expansion cost for a single year under given scenario.

        Args:
            year: Calendar year to calculate.
            params: Scenario parameters (take-up, extensive margin, crowd-out).

        Returns:
            ExpansionYearResult with all cost components.
        """
        baseline_claims = self._get_claims(year)
        awb = self._get_awb(year)

        # Calculate expanded claims (baseline + extensive margin)
        expanded_claims = int(baseline_claims * (1 + params.extensive_margin))

        # Calculate gross expansion benefits paid by EDD
        # = expanded claims × additional weeks × AWB × take-up rate
        gross_cost = (
            expanded_claims
            * ADDITIONAL_WEEKS
            * awb
            * params.take_up_rate
        )
        gross_cost_millions = gross_cost / 1_000_000

        # State administrative costs on gross claims
        gross_admin_cost_millions = gross_cost_millions * self.ADMIN_COST_RATE
        gross_public_outlays_millions = gross_cost_millions + gross_admin_cost_millions

        # Employer crowd-out: benefits that substitute for private employer-paid leave
        # NOTE: This reflects private employer cost offsets, NOT a reduction in EDD DI Fund payouts.
        crowd_out_reduction_millions = gross_cost_millions * params.crowd_out
        net_cost_millions = gross_cost_millions - crowd_out_reduction_millions

        # Administrative cost associated with net transfer
        admin_cost_millions = net_cost_millions * self.ADMIN_COST_RATE
        total_cost_millions = gross_public_outlays_millions  # Sovereign fiscal exposure is gross outlays

        # Modeled 4-week extension claim-equivalents and omitted weeks 1-8 entrant cost sensitivity
        # NOTE: The baseline expansion formula prices ONLY ADDITIONAL_WEEKS (4 weeks) across
        # expanded_claims * take_up_rate. If extensive-margin claims (expanded_claims - baseline_claims)
        # represent newly induced filers who previously took 0 weeks of PFL (rather than a multiplicative
        # scaling on 4-week extension claim-equivalents), they would also draw benefits during weeks 1-8.
        new_entrant_claims = expanded_claims - baseline_claims
        modeled_claim_equivalents = expanded_claims * params.take_up_rate
        entrant_subset_weeks_1_to_8_outlays = (
            (new_entrant_claims * params.take_up_rate * 8.0 * awb / 1_000_000)
            * (1 + self.ADMIN_COST_RATE)
        )
        baseline_avg_duration = 7.2 if year == 2025 else 7.3
        entrant_all_weeks_1_to_8_outlays = (
            (new_entrant_claims * baseline_avg_duration * awb / 1_000_000)
            * (1 + self.ADMIN_COST_RATE)
        )

        return ExpansionYearResult(
            year=year,
            scenario=params.name,
            baseline_claims=baseline_claims,
            expanded_claims=expanded_claims,
            additional_weeks=ADDITIONAL_WEEKS,
            avg_weekly_benefit=awb,
            gross_expansion_cost_millions=gross_cost_millions,
            gross_admin_cost_millions=gross_admin_cost_millions,
            gross_public_outlays_millions=gross_public_outlays_millions,
            crowd_out_reduction_millions=crowd_out_reduction_millions,
            net_expansion_cost_millions=net_cost_millions,
            admin_cost_millions=admin_cost_millions,
            total_expansion_cost_millions=total_cost_millions,
            modeled_extension_claim_equivalents=modeled_claim_equivalents,
            omitted_entrant_weeks_1_to_8_outlays_subset_millions=entrant_subset_weeks_1_to_8_outlays,
            omitted_entrant_weeks_1_to_8_outlays_all_millions=entrant_all_weeks_1_to_8_outlays,
        )

    def project_scenario(
        self,
        scenario_type: ScenarioType,
        start_year: int = 2025,
        end_year: int = 2030
    ) -> ScenarioProjection:
        """
        Project expansion costs for a scenario over multiple years.

        Args:
            scenario_type: Which scenario to project.
            start_year: First year of projection.
            end_year: Last year of projection.

        Returns:
            ScenarioProjection with year-by-year results.
        """
        params = SCENARIOS[scenario_type]
        years = [
            self.calculate_expansion_cost(year, params)
            for year in range(start_year, end_year + 1)
        ]
        return ScenarioProjection(
            scenario_type=scenario_type,
            parameters=params,
            years=years,
        )

    def project_all_scenarios(
        self,
        start_year: int = 2025,
        end_year: int = 2030
    ) -> Dict[ScenarioType, ScenarioProjection]:
        """Project all three scenarios."""
        return {
            scenario_type: self.project_scenario(scenario_type, start_year, end_year)
            for scenario_type in ScenarioType
        }

    def run_sensitivity_analysis(
        self,
        base_year: int = 2026
    ) -> List[SensitivityResult]:
        """
        Run one-at-a-time sensitivity analysis on key parameters.

        Tests how expansion cost varies when each parameter moves
        from its expected value to its low/high bounds.

        Args:
            base_year: Year to use for sensitivity calculations.

        Returns:
            List of SensitivityResult objects, sorted by impact.
        """
        base_params = SCENARIOS[ScenarioType.EXPECTED]
        base_result = self.calculate_expansion_cost(base_year, base_params)
        base_cost = base_result.total_expansion_cost_billions

        results = []

        # Test take-up rate sensitivity
        for low_val, high_val, name in [
            (TAKE_UP_RATE_LOW, TAKE_UP_RATE_HIGH, "Take-up Rate"),
        ]:
            low_params = ScenarioParameters(
                name="test", take_up_rate=low_val,
                extensive_margin=base_params.extensive_margin,
                crowd_out=base_params.crowd_out, description=""
            )
            high_params = ScenarioParameters(
                name="test", take_up_rate=high_val,
                extensive_margin=base_params.extensive_margin,
                crowd_out=base_params.crowd_out, description=""
            )
            low_cost = self.calculate_expansion_cost(base_year, low_params).total_expansion_cost_billions
            high_cost = self.calculate_expansion_cost(base_year, high_params).total_expansion_cost_billions

            results.append(SensitivityResult(
                parameter_name=name,
                base_value=base_params.take_up_rate,
                low_value=low_val,
                high_value=high_val,
                base_cost_billions=base_cost,
                low_cost_billions=low_cost,
                high_cost_billions=high_cost,
            ))

        # Test extensive margin sensitivity
        for low_val, high_val, name in [
            (EXTENSIVE_MARGIN_LOW, EXTENSIVE_MARGIN_HIGH, "Extensive Margin"),
        ]:
            low_params = ScenarioParameters(
                name="test", take_up_rate=base_params.take_up_rate,
                extensive_margin=low_val,
                crowd_out=base_params.crowd_out, description=""
            )
            high_params = ScenarioParameters(
                name="test", take_up_rate=base_params.take_up_rate,
                extensive_margin=high_val,
                crowd_out=base_params.crowd_out, description=""
            )
            low_cost = self.calculate_expansion_cost(base_year, low_params).total_expansion_cost_billions
            high_cost = self.calculate_expansion_cost(base_year, high_params).total_expansion_cost_billions

            results.append(SensitivityResult(
                parameter_name=name,
                base_value=base_params.extensive_margin,
                low_value=low_val,
                high_value=high_val,
                base_cost_billions=base_cost,
                low_cost_billions=low_cost,
                high_cost_billions=high_cost,
            ))

        # Test crowd-out sensitivity (note: high crowd-out = low cost)
        for low_val, high_val, name in [
            (CROWD_OUT_NONE, CROWD_OUT_HIGH, "Crowd-out"),
        ]:
            low_params = ScenarioParameters(
                name="test", take_up_rate=base_params.take_up_rate,
                extensive_margin=base_params.extensive_margin,
                crowd_out=low_val, description=""
            )
            high_params = ScenarioParameters(
                name="test", take_up_rate=base_params.take_up_rate,
                extensive_margin=base_params.extensive_margin,
                crowd_out=high_val, description=""
            )
            # Note: low crowd-out = high cost, high crowd-out = low cost
            low_cost = self.calculate_expansion_cost(base_year, high_params).total_expansion_cost_billions
            high_cost = self.calculate_expansion_cost(base_year, low_params).total_expansion_cost_billions

            results.append(SensitivityResult(
                parameter_name=name,
                base_value=base_params.crowd_out,
                low_value=high_val,  # Inverted for intuitive display
                high_value=low_val,
                base_cost_billions=base_cost,
                low_cost_billions=low_cost,
                high_cost_billions=high_cost,
            ))

        # Sort by cost range (highest impact first)
        results.sort(key=lambda x: x.cost_range_billions, reverse=True)
        return results

    def generate_tornado_diagram(
        self,
        sensitivity_results: List[SensitivityResult],
        output_path: str = None
    ) -> plt.Figure:
        """
        Generate tornado diagram showing parameter sensitivity.

        Uses Caring Policy Brief palette + hatching patterns for B&W printing,
        1:1 native textwidth (6.2 in), 10.5-11.5 pt fonts, and non-overlapping
        external annotations.

        Args:
            sensitivity_results: Results from run_sensitivity_analysis().
            output_path: If provided, save figure to this path.

        Returns:
            matplotlib Figure object.
        """
        fig, ax = plt.subplots(figsize=(6.2, 3.4))

        # Sort by impact (already sorted, but ensure order)
        results = sorted(sensitivity_results, key=lambda x: x.cost_range_billions)

        y_positions = np.arange(len(results))
        base_cost = results[0].base_cost_billions

        heading_blue = '#1F3A4D'
        support_teal = '#1C7C7D'
        charcoal = '#222222'
        bar_h = 0.46

        # Plot bars with Caring Policy Brief colors + hatching for B&W
        for i, result in enumerate(results):
            low_bar = result.low_cost_billions - base_cost
            high_bar = result.high_cost_billions - base_cost

            # SupportTeal with diagonal hatch for "Parameter Low"
            ax.barh(i, low_bar, left=base_cost, height=bar_h, color=support_teal,
                    hatch='///', edgecolor=charcoal, linewidth=1.1,
                    label='Low Bound' if i == 0 else '')
            # HeadingBlue with dot hatch for "Parameter High"
            ax.barh(i, high_bar, left=base_cost, height=bar_h, color=heading_blue,
                    hatch='...', edgecolor=charcoal, linewidth=1.1,
                    label='High Bound' if i == 0 else '')

        # Add vertical line at base
        ax.axvline(x=base_cost, color='#B74B4B', linestyle='--', linewidth=2.0,
                   label=f'Base (${base_cost:.2f}B)')

        # Labels
        ax.set_yticks(y_positions)
        ax.set_yticklabels([r.parameter_name for r in results], fontsize=11.0, fontweight='bold', color=charcoal)

        ax.set_xlabel('Annual Gross Public Outlays ($ Billions)', fontsize=11.5, fontweight='bold', color=heading_blue)
        ax.tick_params(axis='x', labelsize=10.5)
        ax.set_xlim(0.16, 2.10)
        ax.set_ylim(-0.55, 2.55)

        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        ax.xaxis.grid(True, linestyle='--', alpha=0.3)

        # Add legend
        ax.legend(loc='lower right', fontsize=10.5, framealpha=0.95)

        # Add annotations OUTSIDE the bar ends so narrow bars never collide
        for i, result in enumerate(results):
            if abs(result.high_cost_billions - result.low_cost_billions) < 0.01:
                ax.annotate(
                    f'${result.base_cost_billions:.2f}B (no change)',
                    (result.base_cost_billions, i),
                    textcoords="offset points", xytext=(6, 0),
                    ha='left', va='center', fontsize=10.5, fontweight='bold',
                    color=charcoal
                )
            else:
                low_text = f'${result.low_cost_billions:.2f}B'
                high_text = f'${result.high_cost_billions:.2f}B'
                ax.annotate(
                    low_text,
                    (result.low_cost_billions, i),
                    textcoords="offset points", xytext=(-6, 0),
                    ha='right', va='center', fontsize=10.5, fontweight='bold',
                    color=support_teal
                )
                ax.annotate(
                    high_text,
                    (result.high_cost_billions, i),
                    textcoords="offset points", xytext=(6, 0),
                    ha='left', va='center', fontsize=10.5, fontweight='bold',
                    color=heading_blue
                )

        plt.tight_layout(pad=0.55)

        if output_path:
            fig.savefig(output_path, dpi=300, facecolor='white')
            logger.info(f"Tornado diagram saved to {output_path}")

        return fig

    def print_scenario_summary(
        self,
        projections: Dict[ScenarioType, ScenarioProjection]
    ) -> None:
        """Print formatted summary of all scenario projections."""
        print("\n" + "=" * 80)
        print("EXPANSION COST PROJECTIONS BY SCENARIO")
        print("CA PFL Expansion: 8 weeks → 12 weeks (+4 weeks)")
        print("=" * 80)

        for scenario_type in [ScenarioType.FLOOR, ScenarioType.EXPECTED, ScenarioType.CEILING]:
            proj = projections[scenario_type]
            params = proj.parameters

            print(f"\n{'─' * 80}")
            print(f"SCENARIO: {params.name.upper()}")
            print(f"Description: {params.description}")
            print(f"Parameters: {params}")
            print(f"{'─' * 80}")

            print(f"\n{'Year':<6} {'Claims':>10} {'Expanded':>10} {'AWB':>8} "
                  f"{'Gross':>10} {'Net':>10} {'Total':>10}")
            print(f"{'':6} {'(base)':>10} {'(+ext)':>10} {'($)':>8} "
                  f"{'($M)':>10} {'($M)':>10} {'($B)':>10}")
            print("-" * 80)

            for y in proj.years:
                print(f"{y.year:<6} {y.baseline_claims:>10,} {y.expanded_claims:>10,} "
                      f"{y.avg_weekly_benefit:>8,.0f} {y.gross_expansion_cost_millions:>10,.1f} "
                      f"{y.net_expansion_cost_millions:>10,.1f} "
                      f"{y.total_expansion_cost_billions:>10.3f}")

            print("-" * 80)
            print(f"{'TOTAL':<6} {'':>10} {'':>10} {'':>8} {'':>10} {'':>10} "
                  f"{proj.total_cost_billions:>10.3f}")

        print("\n" + "=" * 80)
        print("SCENARIO COMPARISON (6-Year Total: 2025-2030)")
        print("=" * 80)
        for scenario_type in [ScenarioType.FLOOR, ScenarioType.EXPECTED, ScenarioType.CEILING]:
            proj = projections[scenario_type]
            print(f"  {proj.parameters.name:<12}: ${proj.total_cost_billions:.2f}B")
        print("=" * 80)

    def print_sensitivity_summary(
        self,
        sensitivity_results: List[SensitivityResult]
    ) -> None:
        """Print formatted summary of sensitivity analysis."""
        print("\n" + "=" * 80)
        print("PARAMETER SENSITIVITY ANALYSIS (2026)")
        print("=" * 80)
        print(f"\nBase Case (Expected Scenario): "
              f"${sensitivity_results[0].base_cost_billions:.3f}B\n")

        print(f"{'Parameter':<20} {'Low Value':>12} {'High Value':>12} "
              f"{'Cost Range':>12} {'Impact':>10}")
        print("-" * 80)

        for result in sensitivity_results:
            print(f"{result.parameter_name:<20} {result.low_value:>12.0%} "
                  f"{result.high_value:>12.0%} "
                  f"${result.low_cost_billions:.2f}B-${result.high_cost_billions:.2f}B "
                  f"${result.cost_range_billions:>9.2f}B")

        print("=" * 80)
        print("\nKey Finding: Take-up rate is the dominant driver of gross DI Fund")
        print("outlays, followed by extensive margin effects; employer crowd-out")
        print("alters net household wage transfers ($0.30B swing) rather than gross")
        print("state fund disbursements.")


def main():
    """Run expansion scenario modeling and sensitivity analysis."""
    model = ExpansionCostModel()

    # Project all scenarios
    print("\n" + "=" * 80)
    print("PHASE 3: EXPANSION SCENARIO MODELING")
    print("=" * 80)

    projections = model.project_all_scenarios(start_year=2025, end_year=2030)
    model.print_scenario_summary(projections)

    # Run sensitivity analysis
    sensitivity_results = model.run_sensitivity_analysis(base_year=2026)
    model.print_sensitivity_summary(sensitivity_results)

    # Generate tornado diagram
    import os
    from pathlib import Path
    # Use absolute path relative to this script's location
    script_dir = Path(__file__).parent.resolve()
    output_dir = script_dir.parent / "03_outputs" / "figures"
    os.makedirs(output_dir, exist_ok=True)
    tornado_path = output_dir / "fig_tornado_sensitivity.png"

    fig = model.generate_tornado_diagram(sensitivity_results, output_path=tornado_path)

    # Print key findings
    print("\n" + "=" * 80)
    print("KEY FINDINGS")
    print("=" * 80)

    floor_total = projections[ScenarioType.FLOOR].total_cost_billions
    expected_total = projections[ScenarioType.EXPECTED].total_cost_billions
    ceiling_total = projections[ScenarioType.CEILING].total_cost_billions

    print(f"""
    1. COST RANGE (2025-2030 Total):
       - Floor scenario:    ${floor_total:.2f}B (minimal response)
       - Expected scenario: ${expected_total:.2f}B (central estimate)
       - Ceiling scenario:  ${ceiling_total:.2f}B (maximum exposure)

    2. ANNUAL COST (2026, Expected):
       - ${projections[ScenarioType.EXPECTED].years[1].total_expansion_cost_billions:.3f}B additional

    3. KEY DRIVERS (by impact on 2026 gross DI Fund outlay):
       - {sensitivity_results[0].parameter_name}: ${sensitivity_results[0].cost_range_billions:.2f}B range
       - {sensitivity_results[1].parameter_name}: ${sensitivity_results[1].cost_range_billions:.2f}B range
       - {sensitivity_results[2].parameter_name}: ${sensitivity_results[2].cost_range_billions:.2f}B range (gross outlay; $0.30B swing on net household transfers)

    4. POLICY IMPLICATION:
       Expansion costs are most sensitive to take-up assumptions.
       The difference between Floor and Ceiling scenarios is
       ${ceiling_total - floor_total:.2f}B over 6 years.
    """)

    print("=" * 80)
    print(f"Tornado diagram saved to: {tornado_path}")
    print("=" * 80)

    return model, projections, sensitivity_results


if __name__ == "__main__":
    model, projections, sensitivity_results = main()
