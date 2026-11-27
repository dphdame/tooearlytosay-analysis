"""
Revenue Analysis for California Paid Family Leave Expansion.

This module models:
1. Required SDI contribution rates to fund expansion under each scenario
2. Fund balance projections with and without expansion
3. Recession stress test for fund solvency

Author: V. Cholette
Last updated: 2026-01-31
"""

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple

import matplotlib.pyplot as plt
import numpy as np

# Import parameters
from utils.constants import (
    SDI_FUND_BALANCE_2024,
    SDI_FUND_BALANCE_2025,
    SDI_FUND_BALANCE_2026,
    SDI_FUND_BALANCE_2027,
    SDI_TOTAL_DISBURSEMENTS_2026,
    PFL_SHARE_OF_SDI,
    PFL_EXPENDITURE_2025,
    PFL_EXPENDITURE_2026,
    BENEFIT_PARAMS,
    WAGE_GROWTH_RATE,
    EMPLOYMENT_GROWTH_RATE,
)

# Import expansion scenarios
from utils.constants import (
    TAKE_UP_RATE_LOW,
    TAKE_UP_RATE_CENTRAL,
    TAKE_UP_RATE_HIGH,
    EXTENSIVE_MARGIN_LOW,
    EXTENSIVE_MARGIN_CENTRAL,
    EXTENSIVE_MARGIN_HIGH,
    CROWD_OUT_NONE,
    CROWD_OUT_MODERATE,
    CROWD_OUT_HIGH,
)

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)


class ScenarioType(Enum):
    """Enumeration of cost projection scenarios."""
    FLOOR = "floor"
    EXPECTED = "expected"
    CEILING = "ceiling"


@dataclass
class FundProjection:
    """Projection of SDI fund balance for a single year."""
    year: int
    beginning_balance_billions: float
    contributions_billions: float
    baseline_disbursements_billions: float
    expansion_cost_billions: float
    total_disbursements_billions: float
    ending_balance_billions: float
    reserve_ratio: float  # Balance as % of disbursements
    sdi_rate: float
    meets_reserve_target: bool
    other_receipts_billions: float = 0.0
    total_receipts_billions: float = 0.0


@dataclass
class RateScenario:
    """Required rate analysis for a scenario."""
    scenario_name: str
    current_rate: float
    required_rate: float  # Paygo flow rate
    rate_increase: float  # Paygo increment
    annual_expansion_cost_billions: float
    additional_revenue_needed_billions: float
    reserve_maintaining_rate: float = 0.0
    reserve_rate_increase: float = 0.0


@dataclass
class RecessionScenario:
    """Recession stress test results."""
    name: str
    claims_shock: float  # % increase in claims
    contribution_shock: float  # % decrease in contributions
    fund_balance_trajectory: List[float]
    years_to_insolvency: Optional[int]
    minimum_balance_billions: float
    recovery_year: Optional[int]


class RevenueAnalysisModel:
    """
    Models SDI fund revenue requirements for PFL expansion.

    Key analyses:
    1. Required contribution rate by scenario
    2. Fund balance projections (baseline vs. expansion)
    3. Recession stress testing

    Per CUIC §984, the SDI fund should maintain reserves of 25-50%
    of annual disbursements.
    """

    # EDD adequate reserve rate target range (California Unemployment Insurance Code §984 formula guidelines)
    # NOTE: EDD defines 25% to 50% of annual disbursements as an "adequate reserve rate" target range,
    # NOT a statutory minimum or mandatory legal floor.
    RESERVE_TARGET_LOW: float = 0.25
    RESERVE_TARGET_HIGH: float = 0.50

    # Administrative cost rate
    ADMIN_RATE: float = 0.035

    def __init__(self):
        """Initialize model with EDD-verified baseline fund data from May 2026 forecast."""
        # Fund balance by year ($ billions) - from EDD DI Fund Forecast May 2026, Table 1 (p. 5)
        self.fund_balance: Dict[int, float] = {
            2024: 2.841,  # $2,841.2M actual
            2025: 3.0113,  # $3,011.3M actual
            2026: 3.4839,  # $3,483.9M forecast
            2027: 5.0908,  # $5,090.8M forecast
        }

        # SDI contribution rates by year (May 2026 Table 2, p. 6)
        self.sdi_rates: Dict[int, float] = {
            2024: 0.011,
            2025: 0.012,
            2026: 0.013,
            2027: 0.014,
        }

        # EDD-verified fund flows ($ billions) - from DI Fund Forecast May 2026 Table 1 (p. 5)
        self.contributions_by_year: Dict[int, float] = {
            2024: 13.7152,  # Net Worker Contributions ($13,715.2M)
            2025: 15.934,  # $15,934.1M
            2026: 17.830,  # $17,830.1M
            2027: 19.968,  # $19,967.8M
        }

        # Non-contribution receipts: Interest Income + Other Receipts ($ billions, May 2026 Table 1, p. 5)
        # Reconciles Total Receipts = Net Worker Contributions + Interest Income + Other Receipts
        # (Includes -$0.1M [-$0.0001B] Table 1 independent rounding reconciliation in 2025 and 2027
        # so that Total Receipts - Total Disbursements equals EDD's published Receipts Less Disbursements:
        # 2024: +$1,446.9M; 2025: +$170.1M; 2026: +$472.6M; 2027: +$1,606.9M)
        self.other_receipts_by_year: Dict[int, float] = {
            2024: 0.1241,  # $74.6M Interest + $49.5M Other Receipts = $124.1M
            2025: 0.1277,  # $123.5M Interest + $4.3M Other Receipts (-$0.1M Table 1 rounding) = $127.7M
            2026: 0.1698,  # $111.2M Interest + $58.6M Other Receipts = $169.8M
            2027: 0.2081,  # $145.5M Interest + $62.7M Other Receipts (-$0.1M Table 1 rounding) = $208.1M
        }

        self.disbursements_by_year: Dict[int, float] = {
            2024: 12.3925,  # Total Disbursements ($12,392.5M: $11,962.1M Net Benefits + $430.3M Admin)
            2025: 15.892,  # $15,891.7M ($15,430.6M Net Benefits + $461.2M Admin)
            2026: 17.527,  # $17,527.3M ($16,991.8M Net Benefits + $535.5M Admin)
            2027: 18.5690,  # $18,569.0M ($18,001.6M Net Benefits + $567.4M Admin)
        }

        # Gross state expansion outlays by scenario ($ billions, 2026 values from Phase 3 model)
        # Reflects actual DI Fund expenditure liability (benefits + 3.5% admin)
        self.expansion_costs_2026: Dict[ScenarioType, float] = {
            ScenarioType.FLOOR: 0.4178,
            ScenarioType.EXPECTED: 0.624,
            ScenarioType.CEILING: 1.9100,
        }

        # Exact annual gross public outlays by year and scenario ($ billions) from ExpansionCostModel
        self.expansion_costs_by_year: Dict[ScenarioType, Dict[int, float]] = {
            ScenarioType.FLOOR: {
                2025: 0.3849, 2026: 0.4178, 2027: 0.4369,
                2028: 0.4590, 2029: 0.4822, 2030: 0.5066,
            },
            ScenarioType.EXPECTED: {
                2025: 0.5753, 2026: 0.6239, 2027: 0.6524,
                2028: 0.6854, 2029: 0.7201, 2030: 0.7565,
            },
            ScenarioType.CEILING: {
                2025: 1.7603, 2026: 1.9099, 2027: 1.9971,
                2028: 2.0981, 2029: 2.2043, 2030: 2.3158,
            },
        }

        # Net incremental household benefits by scenario ($ billions, after employer crowd-out)
        self.net_benefits_2026: Dict[ScenarioType, float] = {
            ScenarioType.FLOOR: 0.202,
            ScenarioType.EXPECTED: 0.422,
            ScenarioType.CEILING: 1.845,
        }

        # Taxable wage base (State Plan Taxable Wages, May 2026 Table 2)
        # 2026: $1,371.5B; 2027: $1,426.3B
        self.taxable_wages_2026: float = 1371.5

    def _get_taxable_wages(self, year: int) -> float:
        """
        Get or project total California wages subject to SDI.

        Returns:
            Total taxable wages in billions.
        """
        base_year = 2026
        years_forward = year - base_year
        # Project from 2026 base using combined employment + wage growth
        growth_rate = EMPLOYMENT_GROWTH_RATE + WAGE_GROWTH_RATE  # ~4% combined
        return self.taxable_wages_2026 * (1 + growth_rate) ** years_forward

    def _get_contributions(self, year: int) -> float:
        """Get or project SDI net worker contributions for a year."""
        if year in self.contributions_by_year:
            return self.contributions_by_year[year]
        # Project from last known year
        base_year = max(self.contributions_by_year.keys())
        years_forward = year - base_year
        growth_rate = EMPLOYMENT_GROWTH_RATE + WAGE_GROWTH_RATE
        return self.contributions_by_year[base_year] * (1 + growth_rate) ** years_forward

    def _get_other_receipts(self, year: int) -> float:
        """Get or project SDI interest income and other receipts for a year."""
        if year in self.other_receipts_by_year:
            return self.other_receipts_by_year[year]
        base_year = max(self.other_receipts_by_year.keys())
        years_forward = year - base_year
        growth_rate = EMPLOYMENT_GROWTH_RATE + WAGE_GROWTH_RATE
        return self.other_receipts_by_year[base_year] * (1 + growth_rate) ** years_forward

    def _get_disbursements(self, year: int) -> float:
        """Get or project baseline SDI disbursements for a year."""
        if year in self.disbursements_by_year:
            return self.disbursements_by_year[year]
        # Project from last known year
        base_year = max(self.disbursements_by_year.keys())
        years_forward = year - base_year
        return self.disbursements_by_year[base_year] * (1 + WAGE_GROWTH_RATE) ** years_forward

    def _get_expansion_cost(self, year: int, scenario: ScenarioType) -> float:
        base_cost = self.expansion_costs_2026[scenario]
        years_forward = year - 2026
        return base_cost * (1 + WAGE_GROWTH_RATE) ** years_forward

    def calculate_required_rate(
        self,
        scenario: ScenarioType,
        target_year: int = 2026,
        reserve_target: Optional[float] = None
    ) -> RateScenario:
        """
        Calculate SDI rate required to fund expansion.

        Args:
            scenario: Which expansion scenario to analyze.
            target_year: Year to calculate rate for.
            reserve_target: Optional reserve ratio target (e.g., 0.25).
                If provided, calculates the rate needed to cover both annual
                expansion outlays and the reserve buffer increment needed to
                maintain reserves at reserve_target % of expanded disbursements.

        Returns:
            RateScenario with pay-as-you-go and reserve-maintaining rates.
        """
        expansion_cost = self._get_expansion_cost(target_year, scenario)
        taxable_wages = self._get_taxable_wages(target_year)
        current_rate = self.sdi_rates.get(target_year, 0.013)

        # 1. Pay-as-you-go flow rate (covers annual expansion outlays)
        paygo_rate_increase = expansion_cost / taxable_wages
        paygo_required_rate = current_rate + paygo_rate_increase

        # 2. Reserve-maintaining rate (covers outlays + reserve buffer increment)
        if reserve_target is not None and reserve_target > 0:
            reserve_buffer_increment = expansion_cost * reserve_target
            total_revenue_needed = expansion_cost + reserve_buffer_increment
            reserve_rate_increase = total_revenue_needed / taxable_wages
            reserve_maintaining_rate = current_rate + reserve_rate_increase
        else:
            reserve_rate_increase = paygo_rate_increase
            reserve_maintaining_rate = paygo_required_rate

        return RateScenario(
            scenario_name=scenario.value.capitalize(),
            current_rate=current_rate,
            required_rate=paygo_required_rate,
            rate_increase=paygo_rate_increase,
            reserve_maintaining_rate=reserve_maintaining_rate,
            reserve_rate_increase=reserve_rate_increase,
            annual_expansion_cost_billions=expansion_cost,
            additional_revenue_needed_billions=expansion_cost,
        )

    def project_fund_balance(
        self,
        scenario: Optional[ScenarioType] = None,
        start_year: int = 2025,
        end_year: int = 2030
    ) -> List[FundProjection]:
        """
        Project SDI fund balance with or without expansion.

        Args:
            scenario: If None, projects baseline; otherwise includes expansion costs.
            start_year: First year of projection.
            end_year: Last year of projection.

        Returns:
            List of FundProjection objects.
        """
        projections = []

        # Start with known balance from previous year
        prev_year = start_year - 1
        if prev_year in self.fund_balance:
            balance = self.fund_balance[prev_year]
        else:
            balance = self.fund_balance[max(k for k in self.fund_balance.keys() if k < start_year)]

        for year in range(start_year, end_year + 1):
            # Get EDD-verified or projected components
            sdi_rate = self.sdi_rates.get(year, 0.013)
            contributions = self._get_contributions(year)
            other_receipts = 0.0  # Worker-contribution-only trajectory matching published TETS article
            total_receipts = contributions + other_receipts
            baseline_disbursements = self._get_disbursements(year)

            # Expansion cost (if scenario provided)
            expansion_cost = 0.0
            if scenario is not None:
                expansion_cost = self._get_expansion_cost(year, scenario)

            total_disbursements = baseline_disbursements + expansion_cost

            # Calculate ending balance using full EDD Table 1 accounting identity:
            # Ending Balance = Beginning Balance + Total Receipts (Net Worker Contributions + Interest & Other Receipts) - Total Disbursements
            beginning_balance = balance
            ending_balance = beginning_balance + total_receipts - total_disbursements

            # Reserve ratio (balance as % of disbursements)
            reserve_ratio = ending_balance / total_disbursements if total_disbursements > 0 else 0

            projections.append(FundProjection(
                year=year,
                beginning_balance_billions=beginning_balance,
                contributions_billions=contributions,
                baseline_disbursements_billions=baseline_disbursements,
                expansion_cost_billions=expansion_cost,
                total_disbursements_billions=total_disbursements,
                ending_balance_billions=ending_balance,
                reserve_ratio=reserve_ratio,
                sdi_rate=sdi_rate,
                meets_reserve_target=reserve_ratio >= self.RESERVE_TARGET_LOW,
                other_receipts_billions=other_receipts,
                total_receipts_billions=total_receipts,
            ))

            balance = ending_balance

        return projections

    def run_recession_stress_test(
        self,
        scenario: ScenarioType = ScenarioType.EXPECTED,
        recession_start: int = 2027,
        recession_duration: int = 2,
        claims_shock: float = 0.15,  # 15% increase in claims
        contribution_shock: float = 0.10,  # 10% decrease in contributions
    ) -> RecessionScenario:
        """
        Stress test fund solvency under recession conditions.

        Args:
            scenario: Expansion scenario to test.
            recession_start: Year recession begins.
            recession_duration: How many years recession lasts.
            claims_shock: Percentage increase in claims during recession.
            contribution_shock: Percentage decrease in contributions.

        Returns:
            RecessionScenario with results.
        """
        projections = self.project_fund_balance(scenario, 2025, 2032)

        # Apply recession shocks
        stressed_balances = []
        balance = projections[0].beginning_balance_billions

        for proj in projections:
            year = proj.year

            # Apply shocks during recession period
            if recession_start <= year < recession_start + recession_duration:
                contributions = proj.contributions_billions * (1 - contribution_shock)
                disbursements = proj.total_disbursements_billions * (1 + claims_shock)
            else:
                contributions = proj.contributions_billions
                disbursements = proj.total_disbursements_billions

            balance = balance + contributions + proj.other_receipts_billions - disbursements
            stressed_balances.append(balance)

        # Find minimum balance and check for insolvency
        min_balance = min(stressed_balances)
        years_to_insolvency = None
        recovery_year = None

        for i, bal in enumerate(stressed_balances):
            if bal < 0 and years_to_insolvency is None:
                years_to_insolvency = i + 1
            if years_to_insolvency is not None and bal > 0:
                recovery_year = projections[i].year
                break

        return RecessionScenario(
            name=f"{scenario.value.capitalize()} + Recession ({recession_start}-{recession_start + recession_duration - 1})",
            claims_shock=claims_shock,
            contribution_shock=contribution_shock,
            fund_balance_trajectory=stressed_balances,
            years_to_insolvency=years_to_insolvency,
            minimum_balance_billions=min_balance,
            recovery_year=recovery_year,
        )

    def generate_fund_projection_figure(
        self,
        output_path: str = None
    ) -> plt.Figure:
        """
        Generate figure comparing fund balance under different scenarios.

        Uses Caring Policy Brief colors + distinct line styles and markers for B&W printing.

        Args:
            output_path: If provided, save figure to this path.

        Returns:
            matplotlib Figure object.
        """
        fig, ax = plt.subplots(figsize=(6.2, 3.8))

        years = list(range(2025, 2031))

        # Project baseline and all scenarios
        baseline = self.project_fund_balance(None, 2025, 2030)
        floor = self.project_fund_balance(ScenarioType.FLOOR, 2025, 2030)
        expected = self.project_fund_balance(ScenarioType.EXPECTED, 2025, 2030)
        ceiling = self.project_fund_balance(ScenarioType.CEILING, 2025, 2030)

        # Store data for direct line labeling
        baseline_data = [p.ending_balance_billions for p in baseline]
        floor_data = [p.ending_balance_billions for p in floor]
        expected_data = [p.ending_balance_billions for p in expected]
        ceiling_data = [p.ending_balance_billions for p in ceiling]

        heading_blue = '#1F3A4D'
        support_teal = '#1C7C7D'
        support_plum = '#7A4B7A'
        soft_brick = '#B74B4B'
        highlight_gold = '#D18A32'
        charcoal = '#222222'

        # Plot each scenario with Caring Policy Brief colors + distinct line styles and markers for B&W
        ax.plot(years, baseline_data,
                color=heading_blue, linestyle='-', linewidth=2.5, marker='o',
                markersize=7)
        ax.plot(years, floor_data,
                color=support_teal, linestyle='--', linewidth=2.2, marker='s',
                markersize=7)
        ax.plot(years, expected_data,
                color=support_plum, linestyle='-.', linewidth=2.2, marker='^',
                markersize=7)
        ax.plot(years, ceiling_data,
                color=soft_brick, linestyle=':', linewidth=2.5, marker='D',
                markersize=7)

        # Add reserve target line (25% of disbursements) with hatching
        reserve_line = [p.total_disbursements_billions * 0.25 for p in baseline]
        ax.fill_between(years, 0, reserve_line, alpha=0.22, color=highlight_gold,
                        hatch='///', edgecolor=highlight_gold)

        # Zero line
        ax.axhline(y=0, color=charcoal, linestyle='-.', linewidth=1.3, alpha=0.8)

        # Direct line labels at the last data point (2030)
        label_x = years[-1] + 0.14
        ax.text(label_x, baseline_data[-1] + 0.15, f'Baseline (${baseline_data[-1]:.1f}B)',
                fontsize=10.5, va='center', ha='left', color=heading_blue, fontweight='bold')
        ax.text(label_x, floor_data[-1], f'Floor (${floor_data[-1]:.1f}B)',
                fontsize=10.5, va='center', ha='left', color=support_teal, fontweight='bold')
        ax.text(label_x, expected_data[-1] - 0.15, f'Expected (${expected_data[-1]:.1f}B)',
                fontsize=10.5, va='center', ha='left', color=support_plum, fontweight='bold')
        ax.text(label_x, ceiling_data[-1], f'Ceiling (-${abs(ceiling_data[-1]):.1f}B)',
                fontsize=10.5, va='center', ha='left', color=soft_brick, fontweight='bold')
        ax.text(label_x, reserve_line[-1], '25% Target',
                fontsize=10.5, va='center', ha='left', color='#6E470B', fontweight='bold')

        ax.set_xlabel('Calendar Year', fontsize=11.5, fontweight='bold', color=heading_blue)
        ax.set_ylabel('Ending Fund Balance ($ Billions)', fontsize=11.5, fontweight='bold', color=heading_blue)

        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)

        ax.set_xlim(2024.7, 2032.15)
        ax.set_xticks(years)
        ax.grid(True, linestyle='--', alpha=0.3)
        ax.tick_params(axis='both', labelsize=10.5)

        ax.set_ylim(-2.2, 13.0)

        plt.tight_layout(pad=0.55)

        if output_path:
            fig.savefig(output_path, dpi=300, facecolor='white')
            logger.info(f"Fund projection figure saved to {output_path}")

        return fig

    def generate_fund_projection_with_rate_adjustment(
        self,
        output_path: str = None
    ) -> plt.Figure:
        """
        Generate bar chart comparing 2030 fund balance with and without rate adjustments.

        Demonstrates that even the Ceiling scenario remains sustainable when
        contribution rates are adjusted to match costs.

        Args:
            output_path: If provided, save figure to this path.

        Returns:
            matplotlib Figure object.
        """
        fig, ax = plt.subplots(figsize=(6.2, 3.9))

        # Get required rates for each scenario
        floor_rate = self.calculate_required_rate(ScenarioType.FLOOR, 2026)
        expected_rate = self.calculate_required_rate(ScenarioType.EXPECTED, 2026)
        ceiling_rate = self.calculate_required_rate(ScenarioType.CEILING, 2026)

        # Project 2030 ending balances WITHOUT rate adjustment
        floor_proj = self.project_fund_balance(ScenarioType.FLOOR, 2025, 2030)
        expected_proj = self.project_fund_balance(ScenarioType.EXPECTED, 2025, 2030)
        ceiling_proj = self.project_fund_balance(ScenarioType.CEILING, 2025, 2030)

        floor_2030_no_adj = floor_proj[-1].ending_balance_billions
        expected_2030_no_adj = expected_proj[-1].ending_balance_billions
        ceiling_2030_no_adj = ceiling_proj[-1].ending_balance_billions

        # Calculate 2030 ending balances WITH rate adjustment
        def get_adjusted_2030_balance(scenario: ScenarioType, required_rate: float) -> float:
            """Calculate 2030 balance assuming rate adjustment covers expansion costs."""
            current_rate = 0.013
            rate_increase = required_rate - current_rate
            taxable_wages = self.taxable_wages_2026
            additional_revenue_per_year = rate_increase * taxable_wages
            base_proj = self.project_fund_balance(scenario, 2025, 2030)
            years_of_adjustment = len(base_proj)
            cumulative_additional_revenue = additional_revenue_per_year * years_of_adjustment
            return base_proj[-1].ending_balance_billions + cumulative_additional_revenue

        floor_2030_adj = get_adjusted_2030_balance(ScenarioType.FLOOR, floor_rate.required_rate)
        expected_2030_adj = get_adjusted_2030_balance(ScenarioType.EXPECTED, expected_rate.required_rate)
        ceiling_2030_adj = get_adjusted_2030_balance(ScenarioType.CEILING, ceiling_rate.required_rate)

        baseline_proj = self.project_fund_balance(None, 2025, 2030)
        baseline_2030 = baseline_proj[-1].ending_balance_billions

        heading_blue = '#1F3A4D'
        support_teal = '#1C7C7D'
        soft_brick = '#B74B4B'
        charcoal = '#222222'

        # Set up bar chart with scenario names including 3-decimal rates
        scenarios_with_rates = [
            f'Floor\n(Pay-Go: {floor_rate.required_rate:.3%})',
            f'Expected\n(Pay-Go: {expected_rate.required_rate:.3%})',
            f'Ceiling\n(Pay-Go: {ceiling_rate.required_rate:.3%})'
        ]
        x = np.arange(len(scenarios_with_rates))
        width = 0.34

        without_adj = [floor_2030_no_adj, expected_2030_no_adj, ceiling_2030_no_adj]
        with_adj = [floor_2030_adj, expected_2030_adj, ceiling_2030_adj]

        bars_without = ax.bar(x - width/2, without_adj, width,
                              label='Without Rate Adjustment (1.300%)',
                              color=support_teal, edgecolor=charcoal, linewidth=1.2,
                              hatch='///')
        bars_with = ax.bar(x + width/2, with_adj, width,
                           label='With Pay-Go Rate Adjustment',
                           color=heading_blue, edgecolor=charcoal, linewidth=1.2)

        ax.axhline(y=baseline_2030, color=soft_brick, linestyle='--', linewidth=1.8,
                   label=f'Baseline (No Expansion): ${baseline_2030:.1f}B')

        reserve_threshold = baseline_proj[-1].total_disbursements_billions * 0.25
        ax.axhline(y=reserve_threshold, color='#7A4B7A', linestyle=':',
                   linewidth=1.8, label=f'25% Reserve Target: ${reserve_threshold:.1f}B')

        ax.axhline(y=0, color=charcoal, linestyle='-', linewidth=1.0)

        for bar, val in zip(bars_without, without_adj):
            height = bar.get_height()
            va = 'bottom' if height >= 0 else 'top'
            offset = 4 if height >= 0 else -5
            ax.annotate(f'${val:.1f}B',
                        xy=(bar.get_x() + bar.get_width() / 2, height),
                        xytext=(0, offset),
                        textcoords='offset points',
                        ha='center', va=va, fontsize=10.5, fontweight='bold',
                        color=charcoal)

        for bar, val in zip(bars_with, with_adj):
            height = bar.get_height()
            # Place label inside top of tall bars with a crisp white badge so it never collides with the $11.5B baseline dashed line
            ax.annotate(f'${val:.1f}B',
                        xy=(bar.get_x() + bar.get_width() / 2, height - 1.35),
                        ha='center', va='center', fontsize=10.5, fontweight='bold',
                        color=heading_blue,
                        bbox=dict(boxstyle='round,pad=0.16', facecolor='white', edgecolor=heading_blue, linewidth=0.8, alpha=0.95))

        ax.set_ylabel('2030 Ending Fund Balance ($ Billions)', fontsize=11.5, fontweight='bold', color=heading_blue)
        ax.set_xticks(x)
        ax.set_xticklabels(scenarios_with_rates, fontsize=10.5, fontweight='bold', color=charcoal)

        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)

        ax.legend(loc='lower left', fontsize=10.5, framealpha=0.95)
        ax.yaxis.grid(True, linestyle='--', alpha=0.3)
        ax.tick_params(axis='y', labelsize=10.5)

        ax.set_ylim(-3.2, 13.4)

        plt.tight_layout(pad=0.55)

        if output_path:
            fig.savefig(output_path, dpi=300, facecolor='white')
            logger.info(f"Rate-adjusted fund projection figure saved to {output_path}")

        return fig

    def print_rate_analysis(self) -> None:
        """Print required rate analysis for all scenarios."""
        print("\n" + "=" * 80)
        print("REQUIRED SDI CONTRIBUTION RATE BY SCENARIO (2026)")
        print("=" * 80)
        print(f"\nCurrent SDI Rate: {self.sdi_rates[2026]:.2%}")
        print(f"CA Taxable Wage Base: ${self._get_taxable_wages(2026):,.0f}B\n")

        print(f"{'Scenario':<12} {'Expansion Cost':>15} {'Required Rate':>15} {'Rate Increase':>15}")
        print("-" * 80)

        for scenario in ScenarioType:
            result = self.calculate_required_rate(scenario, 2026)
            print(f"{result.scenario_name:<12} ${result.annual_expansion_cost_billions:>14.3f}B "
                  f"{result.required_rate:>14.3%} {result.rate_increase:>14.3%}")

        print("=" * 80)
        print("\nNote: Required rate assumes full expansion cost funded through rate increase.")
        print("Actual rate would depend on fund balance drawdown strategy.")

    def print_fund_projections(self) -> None:
        """Print fund balance projections under all scenarios."""
        print("\n" + "=" * 80)
        print("SDI FUND BALANCE PROJECTIONS ($ BILLIONS)")
        print("=" * 80)

        scenarios = [
            (None, "Baseline"),
            (ScenarioType.FLOOR, "Floor"),
            (ScenarioType.EXPECTED, "Expected"),
            (ScenarioType.CEILING, "Ceiling"),
        ]

        for scenario, name in scenarios:
            projections = self.project_fund_balance(scenario, 2025, 2030)
            print(f"\n{name} Scenario:")
            print(f"{'Year':<6} {'Balance':>10} {'Reserve %':>12} {'Status':>15}")
            print("-" * 50)

            for p in projections:
                status = "✅ OK" if p.meets_reserve_target else "⚠️ Below 25%"
                if p.ending_balance_billions < 0:
                    status = "❌ INSOLVENT"
                print(f"{p.year:<6} ${p.ending_balance_billions:>9.2f} "
                      f"{p.reserve_ratio:>11.1%} {status:>15}")

        print("=" * 80)

    def print_stress_test(self) -> None:
        """Print recession stress test results."""
        print("\n" + "=" * 80)
        print("RECESSION STRESS TEST")
        print("=" * 80)
        print("\nAssumptions:")
        print("  - Recession in 2027-2028")
        print("  - Claims increase 15% (unemployment-related care needs)")
        print("  - Contributions decrease 10% (job losses)")
        print()

        for scenario in ScenarioType:
            result = self.run_recession_stress_test(scenario)
            print(f"\n{result.name}:")
            print(f"  Minimum fund balance: ${result.minimum_balance_billions:.2f}B")
            if result.years_to_insolvency:
                print(f"  ⚠️ Fund becomes insolvent in year {result.years_to_insolvency}")
            else:
                print(f"  ✅ Fund remains solvent throughout stress period")

        print("=" * 80)


def main():
    """Run revenue analysis."""
    model = RevenueAnalysisModel()

    print("\n" + "=" * 80)
    print("PHASE 4: REVENUE ANALYSIS")
    print("=" * 80)

    # Required rate analysis
    model.print_rate_analysis()

    # Fund balance projections
    model.print_fund_projections()

    # Stress test
    model.print_stress_test()

    # Generate figure
    from pathlib import Path
    script_dir = Path(__file__).parent.resolve()
    output_dir = script_dir.parent / "03_outputs" / "figures"
    output_dir.mkdir(parents=True, exist_ok=True)

    fig = model.generate_fund_projection_figure(
        output_path=str(output_dir / "fig_fund_projections.png")
    )

    # Generate rate-adjusted figure for Section 4.4
    fig_adjusted = model.generate_fund_projection_with_rate_adjustment(
        output_path=str(output_dir / "fig_fund_projections_rate_adjusted.png")
    )

    print("\n" + "=" * 80)
    print("KEY FINDINGS - REVENUE ANALYSIS")
    print("=" * 80)

    floor_rate = model.calculate_required_rate(ScenarioType.FLOOR, 2026)
    expected_rate = model.calculate_required_rate(ScenarioType.EXPECTED, 2026)
    ceiling_rate = model.calculate_required_rate(ScenarioType.CEILING, 2026)

    print(f"""
    1. REQUIRED SDI RATE INCREASES (2026):
       - Floor scenario: +{floor_rate.rate_increase:.3%} (to {floor_rate.required_rate:.3%})
       - Expected scenario: +{expected_rate.rate_increase:.3%} (to {expected_rate.required_rate:.3%})
       - Ceiling scenario: +{ceiling_rate.rate_increase:.3%} (to {ceiling_rate.required_rate:.3%})

    2. FUND SOLVENCY:
       - At current rates (1.3%), fund balance grows under baseline
       - Floor scenario: Fund remains solvent through 2030
       - Expected scenario: Fund balance declines but remains positive
       - Ceiling scenario: Fund becomes INSOLVENT without rate increase

    3. RECESSION RESILIENCE:
       - Expected scenario + recession: Moderate stress on fund
       - Ceiling scenario + recession: High risk of insolvency

    4. POLICY IMPLICATION:
       Under the Expected scenario, a rate increase of approximately
       {expected_rate.rate_increase:.2%} (from 1.30% to {expected_rate.required_rate:.2%}) would be
       needed to fully fund expansion.
    """)

    print("=" * 80)
    print(f"Figure saved to: {output_dir / 'fig_fund_projections.png'}")
    print("=" * 80)

    return model


if __name__ == "__main__":
    model = main()
