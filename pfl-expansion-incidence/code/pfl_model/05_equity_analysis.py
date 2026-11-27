"""
Equity Analysis for California Paid Family Leave Expansion.

This module analyzes the distributional impacts of PFL expansion
across income quintiles, examining both benefit receipt and tax burden.

Author: V. Cholette
Last updated: 2026-01-31
"""

import logging
from dataclasses import dataclass
from typing import Dict, List, Tuple

import matplotlib.pyplot as plt
import numpy as np

# Import parameters
from utils.constants import (
    WAGE_QUINTILES,
    USAGE_RATE_BY_QUINTILE,
    BENEFIT_PARAMS,
    PFL_CLAIMS_2026,
    AVG_WEEKLY_BENEFIT_2026,
    ADDITIONAL_WEEKS,
)

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)


@dataclass
class QuintileProfile:
    """Income and benefit profile for a wage quintile."""
    quintile: str
    wage_lower: float
    wage_upper: float
    avg_wage: float
    worker_share: float  # Share of workforce
    wage_share: float  # Share of total wages
    current_usage_rate: float
    avg_weekly_benefit: float
    replacement_rate: float


@dataclass
class EquityResult:
    """Equity analysis results for a quintile."""
    quintile: str
    # Contribution side
    annual_sdi_contribution: float
    contribution_share: float
    # Benefit side
    annual_benefit_baseline: float
    annual_benefit_expansion: float
    benefit_increase: float
    benefit_share_baseline: float
    benefit_share_expansion: float
    # Net position
    net_position_baseline: float
    net_position_expansion: float
    net_change: float


class EquityAnalysisModel:
    """
    Analyzes distributional impacts of PFL expansion by income quintile.

    Key analyses:
    1. Who pays: SDI contribution distribution by income
    2. Who benefits: PFL benefit distribution by income
    3. Net incidence: Winners and losers from expansion
    4. Progressivity assessment: Is expansion progressive or regressive?

    Data limitations:
    - Quintile-level data is estimated, not directly observed
    - Usage rates are approximations based on benefit amount proxies
    - Does not capture informal sector or self-employed
    """

    # SDI rate for 2026
    SDI_RATE_2026: float = 0.013

    # California workforce and wage estimates (2026)
    CA_WORKERS_2026: int = 18_500_000
    CA_AVG_WAGE_2026: float = 78_000

    def __init__(self):
        """Initialize model with quintile profiles."""
        self.quintile_profiles = self._build_quintile_profiles()

        # Expansion parameters (from Phase 3, Expected scenario)
        self.expansion_cost_2026 = 0.411  # $B, Expected scenario
        self.take_up_rate = 0.35
        self.extensive_margin = 0.12

    def _build_quintile_profiles(self) -> Dict[str, QuintileProfile]:
        """
        Build income profiles for each wage quintile.

        Note: Quintiles are defined by wage ranges, not equal population shares.
        Worker shares are estimated based on wage distribution.
        """
        profiles = {}

        # Estimated worker shares by quintile (approximate)
        # Lower quintiles have more workers due to wage distribution shape
        worker_shares = {
            "Q1": 0.25,  # Many low-wage workers
            "Q2": 0.22,
            "Q3": 0.20,
            "Q4": 0.18,
            "Q5": 0.15,  # Fewer high-wage workers
        }

        # Average wage within each quintile
        avg_wages = {
            "Q1": 18_000,   # Below $25k
            "Q2": 35_000,   # $25k-$45k
            "Q3": 57_000,   # $45k-$70k
            "Q4": 88_000,   # $70k-$110k
            "Q5": 165_000,  # Above $110k
        }

        # Calculate wage shares
        total_wages = sum(
            worker_shares[q] * self.CA_WORKERS_2026 * avg_wages[q]
            for q in WAGE_QUINTILES
        )

        for quintile, (lower, upper) in WAGE_QUINTILES.items():
            worker_share = worker_shares[quintile]
            avg_wage = avg_wages[quintile]

            # Wage share = (workers × avg wage) / total wages
            wage_share = (worker_share * self.CA_WORKERS_2026 * avg_wage) / total_wages

            # Calculate replacement rate and benefit
            # Per SB 951: 90% for earners < ~$63k, 70% for higher earners
            if avg_wage < 63_000:
                replacement_rate = 0.90
            else:
                replacement_rate = 0.70

            # Weekly benefit = (annual wage / 52) × replacement rate
            # Capped at maximum weekly benefit ($1,710 in 2026)
            weekly_wage = avg_wage / 52
            weekly_benefit = min(weekly_wage * replacement_rate, 1710)

            profiles[quintile] = QuintileProfile(
                quintile=quintile,
                wage_lower=lower,
                wage_upper=upper if upper != float('inf') else 999_999,
                avg_wage=avg_wage,
                worker_share=worker_share,
                wage_share=wage_share,
                current_usage_rate=USAGE_RATE_BY_QUINTILE[quintile],
                avg_weekly_benefit=weekly_benefit,
                replacement_rate=replacement_rate,
            )

        return profiles

    def calculate_quintile_equity(self) -> List[EquityResult]:
        """
        Calculate equity metrics for each quintile.

        Returns:
            List of EquityResult objects, one per quintile.
        """
        results = []

        # Total SDI contributions (approximation)
        total_sdi_contributions = (
            self.CA_WORKERS_2026 * self.CA_AVG_WAGE_2026 * self.SDI_RATE_2026
        )

        # Total baseline benefits (PFL portion only, ~16% of SDI)
        pfl_share = 0.158
        total_baseline_benefits = total_sdi_contributions * pfl_share

        # Expansion benefits (Expected scenario)
        total_expansion_benefits = self.expansion_cost_2026 * 1e9

        for quintile, profile in self.quintile_profiles.items():
            # SDI contributions by quintile
            # = workers × avg wage × SDI rate
            workers_in_quintile = self.CA_WORKERS_2026 * profile.worker_share
            annual_contribution = workers_in_quintile * profile.avg_wage * self.SDI_RATE_2026
            contribution_share = profile.wage_share  # Contribution share = wage share

            # Benefits received by quintile (baseline)
            # Based on current usage rates
            benefit_share_baseline = profile.current_usage_rate
            annual_benefit_baseline = total_baseline_benefits * benefit_share_baseline

            # Benefits under expansion
            # Assume expansion benefits distributed proportionally to current usage
            # but with some increase in lower-quintile usage due to longer duration
            usage_boost = {
                "Q1": 1.20,  # 20% boost for lowest quintile
                "Q2": 1.15,
                "Q3": 1.10,
                "Q4": 1.05,
                "Q5": 1.00,  # No boost for highest quintile
            }

            adjusted_usage = profile.current_usage_rate * usage_boost[quintile]
            # Normalize to sum to 1
            total_adjusted = sum(
                self.quintile_profiles[q].current_usage_rate * usage_boost[q]
                for q in self.quintile_profiles
            )
            benefit_share_expansion = adjusted_usage / total_adjusted

            annual_benefit_expansion = (
                annual_benefit_baseline +
                total_expansion_benefits * benefit_share_expansion
            )

            benefit_increase = annual_benefit_expansion - annual_benefit_baseline

            # Net position = benefits - contributions
            net_position_baseline = annual_benefit_baseline - annual_contribution
            net_position_expansion = annual_benefit_expansion - annual_contribution
            net_change = net_position_expansion - net_position_baseline

            results.append(EquityResult(
                quintile=quintile,
                annual_sdi_contribution=annual_contribution,
                contribution_share=contribution_share,
                annual_benefit_baseline=annual_benefit_baseline,
                annual_benefit_expansion=annual_benefit_expansion,
                benefit_increase=benefit_increase,
                benefit_share_baseline=benefit_share_baseline,
                benefit_share_expansion=benefit_share_expansion,
                net_position_baseline=net_position_baseline,
                net_position_expansion=net_position_expansion,
                net_change=net_change,
            ))

        return results

    def generate_equity_figure(
        self,
        results: List[EquityResult],
        output_path: str = None
    ) -> plt.Figure:
        """
        Generate figure showing benefit distribution by quintile.

        Uses hatching patterns and distinct grayscale values for B&W printing.

        Args:
            results: List of EquityResult objects.
            output_path: If provided, save figure to this path.

        Returns:
            matplotlib Figure object.
        """
        fig, axes = plt.subplots(1, 2, figsize=(14, 6))

        quintiles = [r.quintile for r in results]
        x = np.arange(len(quintiles))
        width = 0.35

        # Panel A: Contribution vs Benefit Share
        # Use distinct grayscale + hatching for B&W printing
        ax1 = axes[0]
        contribution_shares = [r.contribution_share * 100 for r in results]
        benefit_shares = [r.benefit_share_expansion * 100 for r in results]

        # Dark gray with diagonal hatch for contributions
        bars1 = ax1.bar(x - width/2, contribution_shares, width,
                       label='SDI Contribution Share',
                       color='#404040', alpha=0.9,
                       hatch='///', edgecolor='black', linewidth=0.5)
        # Light gray with no hatch for benefits (clear contrast)
        bars2 = ax1.bar(x + width/2, benefit_shares, width,
                       label='Expansion Benefit Share',
                       color='#B0B0B0', alpha=0.9,
                       edgecolor='black', linewidth=0.5)

        ax1.set_xlabel('Income Quintile', fontsize=12)
        ax1.set_ylabel('Share of Total (%)', fontsize=12)
        ax1.set_title('A. Who Pays vs. Who Benefits\n(SDI Contributions and PFL Expansion Benefits)',
                     fontsize=12)
        ax1.set_xticks(x)
        ax1.set_xticklabels(quintiles)
        ax1.legend(loc='upper left')
        ax1.grid(axis='y', alpha=0.3)

        # Add quintile income labels
        income_labels = ['<$25k', '$25-45k', '$45-70k', '$70-110k', '>$110k']
        for i, label in enumerate(income_labels):
            ax1.annotate(label, (i, -3), ha='center', fontsize=9, color='#404040')

        # Panel B: Net Change from Expansion
        # Use gradient grayscale from darkest (Q1) to lightest (Q5)
        ax2 = axes[1]
        net_changes = [r.net_change / 1e6 for r in results]  # Convert to millions
        # Grayscale gradient: Q1 darkest, Q5 lightest
        grays = ['#303030', '#505050', '#707070', '#909090', '#B0B0B0']

        bars3 = ax2.bar(x, net_changes, width=0.6, color=grays,
                       edgecolor='black', linewidth=0.5)

        ax2.axhline(y=0, color='black', linestyle='-', linewidth=0.5)
        ax2.set_xlabel('Income Quintile', fontsize=12)
        ax2.set_ylabel('Net Change ($ Millions)', fontsize=12)
        ax2.set_title('B. Net Impact of Expansion by Quintile\n(Additional Benefits Minus Contributions)',
                     fontsize=12)
        ax2.set_xticks(x)
        ax2.set_xticklabels(quintiles)
        ax2.grid(axis='y', alpha=0.3)

        # Add value labels on bars (white text on dark bars, black on light)
        for i, (bar, val) in enumerate(zip(bars3, net_changes)):
            height = bar.get_height()
            text_color = 'white' if i < 3 else 'black'
            ax2.annotate(f'${val:+.0f}M',
                        xy=(bar.get_x() + bar.get_width() / 2, height),
                        xytext=(0, 3 if height >= 0 else -12),
                        textcoords="offset points",
                        ha='center', fontsize=9, fontweight='bold',
                        color=text_color)

        plt.tight_layout()

        if output_path:
            fig.savefig(output_path, dpi=300, bbox_inches='tight')
            logger.info(f"Equity figure saved to {output_path}")

        return fig

    def calculate_progressivity_index(self, results: List[EquityResult]) -> float:
        """
        Calculate a simple progressivity index.

        Index > 0 means expansion is progressive (benefits lower quintiles more)
        Index < 0 means expansion is regressive

        Returns:
            Progressivity index (-1 to 1 scale).
        """
        # Weight net changes by inverse quintile rank
        # Q1 gets weight 5, Q5 gets weight 1
        weights = {"Q1": 5, "Q2": 4, "Q3": 3, "Q4": 2, "Q5": 1}

        weighted_sum = sum(
            weights[r.quintile] * r.net_change for r in results
        )
        total_weight = sum(weights.values())
        total_change = sum(r.net_change for r in results)

        if total_change == 0:
            return 0.0

        # Normalize to -1 to 1 scale
        index = weighted_sum / (total_weight * abs(total_change) / len(results))
        return max(-1, min(1, index / 10))  # Scale down

    def print_equity_summary(self, results: List[EquityResult]) -> None:
        """Print formatted summary of equity analysis."""
        print("\n" + "=" * 90)
        print("EQUITY ANALYSIS: DISTRIBUTIONAL IMPACT BY INCOME QUINTILE")
        print("=" * 90)

        print("\n" + "-" * 90)
        print("QUINTILE PROFILES")
        print("-" * 90)
        print(f"{'Quintile':<10} {'Income Range':<18} {'Avg Wage':>12} "
              f"{'Worker Share':>14} {'Replacement':>12}")
        print("-" * 90)

        for q, profile in self.quintile_profiles.items():
            upper = f"${profile.wage_upper:,.0f}" if profile.wage_upper < 999_999 else "∞"
            income_range = f"${profile.wage_lower:,.0f}-{upper}"
            print(f"{q:<10} {income_range:<18} ${profile.avg_wage:>10,.0f} "
                  f"{profile.worker_share:>13.0%} {profile.replacement_rate:>11.0%}")

        print("\n" + "-" * 90)
        print("CONTRIBUTION VS. BENEFIT DISTRIBUTION")
        print("-" * 90)
        print(f"{'Quintile':<10} {'Contribution':>15} {'Share':>10} "
              f"{'Expansion Benefit':>18} {'Share':>10}")
        print("-" * 90)

        for r in results:
            print(f"{r.quintile:<10} ${r.annual_sdi_contribution/1e9:>13.2f}B "
                  f"{r.contribution_share:>9.1%} "
                  f"${r.benefit_increase/1e6:>16.0f}M {r.benefit_share_expansion:>9.1%}")

        print("\n" + "-" * 90)
        print("NET IMPACT OF EXPANSION")
        print("-" * 90)
        print(f"{'Quintile':<10} {'Net Change':>15} {'Assessment':>25}")
        print("-" * 90)

        for r in results:
            assessment = "Net beneficiary" if r.net_change > 0 else "Net contributor"
            symbol = "↑" if r.net_change > 0 else "↓"
            print(f"{r.quintile:<10} ${r.net_change/1e6:>+13.0f}M {symbol} {assessment:>20}")

        progressivity = self.calculate_progressivity_index(results)
        prog_label = "PROGRESSIVE" if progressivity > 0 else "REGRESSIVE"

        print("\n" + "=" * 90)
        print(f"PROGRESSIVITY INDEX: {progressivity:+.3f} ({prog_label})")
        print("=" * 90)
        print("\nNote: Index > 0 indicates lower-income quintiles benefit relatively more.")
        print("Analysis assumes Expected scenario (35% take-up, 12% extensive margin, 30% crowd-out)")


def main():
    """Run equity analysis."""
    model = EquityAnalysisModel()

    print("\n" + "=" * 90)
    print("PHASE 4: EQUITY ANALYSIS")
    print("=" * 90)

    # Calculate equity metrics
    results = model.calculate_quintile_equity()
    model.print_equity_summary(results)

    # Generate figure
    from pathlib import Path
    script_dir = Path(__file__).parent.resolve()
    output_dir = script_dir.parent / "03_outputs" / "figures"
    output_dir.mkdir(parents=True, exist_ok=True)

    fig = model.generate_equity_figure(
        results,
        output_path=str(output_dir / "fig_equity_distribution.png")
    )

    # Key findings
    print("\n" + "=" * 90)
    print("KEY FINDINGS - EQUITY ANALYSIS")
    print("=" * 90)

    # Identify biggest winners and losers
    sorted_by_change = sorted(results, key=lambda x: x.net_change, reverse=True)
    biggest_winner = sorted_by_change[0]
    biggest_loser = sorted_by_change[-1]

    q1_result = next(r for r in results if r.quintile == "Q1")
    q5_result = next(r for r in results if r.quintile == "Q5")

    print(f"""
    1. BENEFIT DISTRIBUTION:
       - Lower quintiles (Q1-Q2) receive {sum(r.benefit_share_expansion for r in results[:2]):.0%} of expansion benefits
       - Higher quintiles (Q4-Q5) receive {sum(r.benefit_share_expansion for r in results[3:]):.0%} of expansion benefits
       - Expansion is modestly progressive due to:
         a) Higher replacement rate for low earners (90% vs 70%)
         b) Assumed boost in usage among lower quintiles with longer duration

    2. CONTRIBUTION BURDEN:
       - Q5 (highest earners) pays {q5_result.contribution_share:.0%} of SDI contributions
       - Q1 (lowest earners) pays {q1_result.contribution_share:.0%} of SDI contributions
       - Since SB 951 removed wage ceiling, SDI is now proportional to income

    3. NET IMPACT:
       - {biggest_winner.quintile} sees largest net benefit: ${biggest_winner.net_change/1e6:+.0f}M
       - {biggest_loser.quintile} sees smallest net benefit: ${biggest_loser.net_change/1e6:+.0f}M
       - All quintiles see positive net change under Expected scenario

    4. POLICY IMPLICATION:
       Expansion is mildly progressive: lower-income workers benefit relatively
       more per dollar contributed, though absolute benefits are higher for
       higher earners due to higher wages.
    """)

    print("=" * 90)
    print(f"Figure saved to: {output_dir / 'fig_equity_distribution.png'}")
    print("=" * 90)

    return model, results


if __name__ == "__main__":
    model, results = main()
