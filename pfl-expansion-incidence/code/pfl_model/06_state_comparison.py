"""
State Comparison Analysis for California Paid Family Leave Expansion.

This module compares California's PFL program with peer states (WA, CO, NY, NJ)
to contextualize the proposed expansion from 8 to 12 weeks.

Author: V. Cholette
Last updated: 2026-01-31
"""

import logging
from dataclasses import dataclass
from typing import Dict, List, Optional

import matplotlib.pyplot as plt
import numpy as np

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)


@dataclass
class StatePFLProgram:
    """Profile of a state paid family leave program."""
    state: str
    program_name: str
    year_enacted: int
    max_duration_weeks: int
    wage_replacement_rate: float  # Average/typical rate
    max_weekly_benefit: float  # 2025
    employee_contribution_rate: float  # 2025
    employer_contribution_rate: float
    covers_medical: bool
    annual_claims: Optional[int]  # Most recent
    annual_benefits_millions: Optional[float]  # Most recent
    avg_weekly_benefit: Optional[float]  # Most recent


# State program data (CA 2026 forecast baseline; peer states published 2024-2025 schedules)
STATE_PROGRAMS: Dict[str, StatePFLProgram] = {
    "CA_Current": StatePFLProgram(
        state="California (Current)",
        program_name="CA PFL",
        year_enacted=2004,
        max_duration_weeks=8,
        wage_replacement_rate=0.80,  # Average of 70-90%
        max_weekly_benefit=1765,
        employee_contribution_rate=0.0130,  # 1.300% SDI rate for 2026
        employer_contribution_rate=0.0,
        covers_medical=False,  # SDI is separate
        annual_claims=330000,  # 2026 forecast
        annual_benefits_millions=2690,  # 2026 forecast
        avg_weekly_benefit=1165,  # 2026 forecast
    ),
    "CA_Expanded": StatePFLProgram(
        state="California (Expanded)",
        program_name="CA PFL (12 weeks)",
        year_enacted=2004,
        max_duration_weeks=12,
        wage_replacement_rate=0.80,
        max_weekly_benefit=1765,
        employee_contribution_rate=0.01345,  # Expected scenario rate
        employer_contribution_rate=0.0,
        covers_medical=False,
        annual_claims=369600,  # With 12% extensive margin
        annual_benefits_millions=3293,  # Baseline ($2,690M) + Expected expansion benefits ($603M)
        avg_weekly_benefit=1165,
    ),
    "WA": StatePFLProgram(
        state="Washington",
        program_name="WA PFML",
        year_enacted=2020,
        max_duration_weeks=12,
        wage_replacement_rate=0.90,
        max_weekly_benefit=1542,
        employee_contribution_rate=0.0066,
        employer_contribution_rate=0.0026,
        covers_medical=True,
        annual_claims=233000,  # 2024 projection from Jan-Sep data
        annual_benefits_millions=1800,  # 2024 projection
        avg_weekly_benefit=878,
    ),
    "CO": StatePFLProgram(
        state="Colorado",
        program_name="CO FAMLI",
        year_enacted=2024,
        max_duration_weeks=12,
        wage_replacement_rate=0.90,
        max_weekly_benefit=1350,
        employee_contribution_rate=0.0045,
        employer_contribution_rate=0.0045,
        covers_medical=True,
        annual_claims=135000,  # 2024 first year
        annual_benefits_millions=688,
        avg_weekly_benefit=914,
    ),
    "NY": StatePFLProgram(
        state="New York",
        program_name="NY PFL",
        year_enacted=2018,
        max_duration_weeks=12,
        wage_replacement_rate=0.67,
        max_weekly_benefit=1151,
        employee_contribution_rate=0.00388,
        employer_contribution_rate=0.0,
        covers_medical=False,
        annual_claims=156000,  # 2021
        annual_benefits_millions=872,  # 2021
        avg_weekly_benefit=None,
    ),
    "NJ": StatePFLProgram(
        state="New Jersey",
        program_name="NJ FLI",
        year_enacted=2009,
        max_duration_weeks=12,
        wage_replacement_rate=0.85,
        max_weekly_benefit=1055,
        employee_contribution_rate=0.0033,
        employer_contribution_rate=0.0,
        covers_medical=False,
        annual_claims=None,
        annual_benefits_millions=477,  # 2023
        avg_weekly_benefit=878,
    ),
}


class StateComparisonModel:
    """
    Compares California PFL with peer state programs.

    Key comparisons:
    1. Duration and wage replacement
    2. Contribution rates (employee vs employer)
    3. Maximum weekly benefit
    4. Program maturity and claims volume
    """

    def __init__(self):
        """Initialize with state program data."""
        self.programs = STATE_PROGRAMS

    def generate_comparison_figure(
        self,
        output_path: str = None
    ) -> plt.Figure:
        """
        Generate two-panel vertically stacked comparison figure (6.2 in wide):
        Panel A: Duration vs Wage Replacement Rate (%)
        Panel B: Maximum Weekly Benefit ($)

        Uses Caring Policy Brief colors + distinct hatching and markers for B&W printing.

        Args:
            output_path: If provided, save figure to this path.

        Returns:
            matplotlib Figure object.
        """
        fig, axes = plt.subplots(2, 1, figsize=(6.2, 5.2))

        heading_blue = "#1F3A4D"
        support_teal = "#1C7C7D"
        support_plum = "#7A4B7A"
        highlight_gold = "#D18A32"
        soft_brick = "#B74B4B"
        light_neutral = "#DCE3E8"
        charcoal = "#222222"

        comparison_states = ["CA_Current", "CA_Expanded", "WA", "CO", "NY", "NJ"]

        colors = {
            "CA_Current": support_teal,
            "CA_Expanded": heading_blue,
            "WA": support_plum,
            "CO": highlight_gold,
            "NY": soft_brick,
            "NJ": light_neutral,
        }
        markers = {
            "CA_Current": "o",
            "CA_Expanded": "s",
            "WA": "^",
            "CO": "D",
            "NY": "v",
            "NJ": "p",
        }

        # Panel A: Duration vs Wage Replacement
        ax1 = axes[0]
        x_offsets = {"WA": -0.24, "CO": 0.24}
        for key in comparison_states:
            prog = self.programs[key]
            ax1.scatter(
                prog.max_duration_weeks + x_offsets.get(key, 0.0),
                prog.wage_replacement_rate * 100,
                s=155,
                c=colors[key],
                marker=markers[key],
                label=prog.state,
                edgecolors=charcoal,
                linewidths=1.3,
                zorder=4,
            )

        ax1.set_xlabel('Maximum Duration (Weeks)', fontsize=11.0, fontweight='bold', color=heading_blue)
        ax1.set_ylabel('Wage Replacement Rate (%)', fontsize=11.0, fontweight='bold', color=heading_blue)
        ax1.set_title('A. Maximum Duration vs. Wage Replacement Rate', fontsize=11.5, fontweight='bold', color=heading_blue, pad=8)
        ax1.legend(loc='lower left', ncol=2, fontsize=10.5, framealpha=0.95)
        ax1.grid(True, linestyle='--', alpha=0.3)
        ax1.set_xlim(6.2, 13.4)
        ax1.set_ylim(58, 95)
        ax1.tick_params(axis='both', labelsize=10.5)
        ax1.spines['top'].set_visible(False)
        ax1.spines['right'].set_visible(False)

        # Add arrow showing CA expansion
        ax1.annotate(
            '', xy=(11.75, 80), xytext=(8.25, 80),
            arrowprops=dict(arrowstyle='->', color=heading_blue, lw=2.2)
        )
        ax1.text(10.0, 82.0, 'CA Expansion (+4 Wks)', ha='center', fontsize=10.5, fontweight='bold', color=heading_blue)

        # Panel B: Maximum Weekly Benefit
        ax2 = axes[1]
        states_for_bar = ["CA_Current", "WA", "CO", "NY", "NJ"]
        x = np.arange(len(states_for_bar))
        benefits = [self.programs[s].max_weekly_benefit for s in states_for_bar]
        bar_colors = [heading_blue, support_teal, support_plum, highlight_gold, light_neutral]
        hatches = ['', '///', '...', 'xxx', '--']

        bars = ax2.bar(x, benefits, width=0.56, color=bar_colors, edgecolor=charcoal, linewidth=1.2)
        for bar, hatch in zip(bars, hatches):
            bar.set_hatch(hatch)

        ax2.set_xticks(x)
        _state_labels = {
            "CA_Current": "California\n(2026 Fcst.)",
            "WA": "Washington\n(2024–25)",
            "CO": "Colorado\n(2024–25)",
            "NY": "New York\n(2024–25)",
            "NJ": "New Jersey\n(2024–25)",
        }
        ax2.set_xticklabels(
            [_state_labels[s] for s in states_for_bar],
            fontsize=10.5, fontweight='bold', color=charcoal
        )
        ax2.set_ylabel('Maximum Weekly Benefit ($)', fontsize=11.0, fontweight='bold', color=heading_blue)
        ax2.set_title('B. Maximum Weekly Benefit Cap ($)', fontsize=11.5, fontweight='bold', color=heading_blue, pad=8)
        ax2.set_ylim(0, 2120)
        ax2.grid(axis='y', linestyle='--', alpha=0.3)
        ax2.tick_params(axis='y', labelsize=10.5)
        ax2.spines['top'].set_visible(False)
        ax2.spines['right'].set_visible(False)

        # Add value labels above each bar
        for bar, val in zip(bars, benefits):
            ax2.text(
                bar.get_x() + bar.get_width() / 2.0, bar.get_height() + 35,
                f'${val:,.0f}', ha='center', va='bottom', fontsize=10.5, fontweight='bold', color=charcoal
            )

        plt.tight_layout(pad=0.85, h_pad=0.75)

        if output_path:
            fig.savefig(output_path, dpi=300, facecolor='white')
            logger.info(f"State comparison figure saved to {output_path}")

        return fig

    def print_comparison_matrix(self) -> None:
        """Print formatted comparison matrix."""
        print("\n" + "=" * 100)
        print("STATE PAID FAMILY LEAVE PROGRAM COMPARISON")
        print("=" * 100)

        print(f"\n{'State':<25} {'Duration':<10} {'Wage Repl':<12} {'Max Benefit':<14} "
              f"{'Employee Rate':<15} {'Medical':<10}")
        print("-" * 100)

        for key in ["CA_Current", "CA_Expanded", "WA", "CO", "NY", "NJ"]:
            prog = self.programs[key]
            medical = "Yes" if prog.covers_medical else "No"
            print(f"{prog.state:<25} {prog.max_duration_weeks:>6} wks "
                  f"{prog.wage_replacement_rate:>10.0%} "
                  f"${prog.max_weekly_benefit:>11,.0f} "
                  f"{prog.employee_contribution_rate:>13.3%} "
                  f"{medical:>10}")

        print("=" * 100)

    def print_positioning_analysis(self) -> None:
        """Print analysis of CA's position relative to peers."""
        print("\n" + "=" * 100)
        print("CALIFORNIA'S POSITION AFTER EXPANSION")
        print("=" * 100)

        ca_current = self.programs["CA_Current"]
        ca_expanded = self.programs["CA_Expanded"]
        wa = self.programs["WA"]
        co = self.programs["CO"]

        print(f"""
    DURATION:
    - Current: California offers 8 weeks, shortest among peer states
    - Post-expansion: 12 weeks, matching WA, CO, NY, and NJ
    - Gap closed: California would align with all peer states

    WAGE REPLACEMENT:
    - California: 70-90% (avg ~80%)
    - Washington: Up to 90% (tiered)
    - Colorado: Up to 90% (tiered)
    - New York: 67% (lowest among peers)
    - New Jersey: 85%
    - Assessment: California competitive on wage replacement

    MAXIMUM WEEKLY BENEFIT (CA 2026 forecast vs. peer 2024-2025 schedules):
    - California (2026): ${ca_current.max_weekly_benefit:,} (HIGHEST)
    - Washington (2024-2025): ${wa.max_weekly_benefit:,}
    - Colorado (2024-2025): ${co.max_weekly_benefit:,}
    - Assessment: California offers highest maximum benefit

    CONTRIBUTION RATE:
    - California: {ca_current.employee_contribution_rate:.2%} (employee-only)
    - Washington: 0.92% total (0.66% employee + 0.26% employer)
    - Colorado: 0.90% total (0.45% + 0.45% shared)
    - Assessment: California rate is higher but funds robust benefits

    EXPANSION RATE IMPACT:
    - Current rate: {ca_current.employee_contribution_rate:.2%}
    - Post-expansion (Expected): {ca_expanded.employee_contribution_rate:.3%}
    - Increase: +{(ca_expanded.employee_contribution_rate - ca_current.employee_contribution_rate)*100:.3f}%

    KEY FINDING:
    Post-expansion, California would offer:
    - Duration: Matching peer states (12 weeks)
    - Replacement rate: Competitive (70-90%)
    - Maximum benefit: Highest ($1,765)
    - Contribution rate: Moderate increase required
        """)

        print("=" * 100)

    def print_lessons_learned(self) -> None:
        """Print lessons from peer state experiences."""
        print("\n" + "=" * 100)
        print("LESSONS FROM PEER STATES")
        print("=" * 100)

        print("""
    WASHINGTON (Priority Comparator - 5 years of operation):
    - Program has paid $4.2B+ in benefits since 2020
    - 700,000+ approved applications through 2023
    - Premium rate has been stable (0.92% for 2025)
    - Fund has maintained solvency despite COVID-era surge
    - Key lesson: Integrated family + medical model works

    COLORADO (First-Year Data - 2024):
    - 135,000+ claims processed in first year
    - $688M in benefits paid
    - 60% of claims for own medical condition
    - Average leave duration: 52 days (7.4 weeks)
    - Key lesson: Strong first-year uptake demonstrates latent demand

    NEW YORK (Mature Program - Since 2018):
    - Lowest wage replacement rate (67%)
    - 71% of claims for bonding, 28% for family care
    - Key lesson: Lower replacement may limit take-up

    NEW JERSEY (Oldest After CA - Since 2009):
    - Similar structure to CA (employee-funded, separate TDI)
    - 85% replacement rate more generous than NY
    - Key lesson: Longer duration (12 weeks) sustainable long-term
        """)

        print("=" * 100)


def main():
    """Run state comparison analysis."""
    model = StateComparisonModel()

    print("\n" + "=" * 100)
    print("PHASE 5: STATE COMPARISON ANALYSIS")
    print("=" * 100)

    # Print comparison matrix
    model.print_comparison_matrix()

    # Print positioning analysis
    model.print_positioning_analysis()

    # Print lessons learned
    model.print_lessons_learned()

    # Generate figure
    from pathlib import Path
    script_dir = Path(__file__).parent.resolve()
    output_dir = script_dir.parent / "03_outputs" / "figures"
    output_dir.mkdir(parents=True, exist_ok=True)

    fig = model.generate_comparison_figure(
        output_path=str(output_dir / "fig_state_comparison.png")
    )

    print("\n" + "=" * 100)
    print("KEY FINDINGS - STATE COMPARISON")
    print("=" * 100)

    print("""
    1. DURATION GAP:
       California is the ONLY state among peers with <12 weeks duration.
       Expansion would close this gap completely.

    2. BENEFIT GENEROSITY:
       California already offers the highest maximum weekly benefit ($1,765).
       Combined with 90% replacement for low earners, benefits are competitive.

    3. CONTRIBUTION MODEL:
       California uses employee-only funding (like NY, NJ).
       WA and CO use shared employee-employer funding.
       Post-expansion rate (1.345%) remains reasonable.

    4. PROGRAM MATURITY:
       California was the first state (2004) but has shortest duration.
       Washington's 5-year experience shows 12-week duration is sustainable.
       Colorado's first-year shows strong demand for expanded leave.

    5. POLICY IMPLICATION:
       Expansion would make California competitive with peer states
       while maintaining its position as the state with the highest
       maximum weekly benefit.
    """)

    print("=" * 100)
    print(f"Figure saved to: {output_dir / 'fig_state_comparison.png'}")
    print("=" * 100)

    return model


if __name__ == "__main__":
    model = main()
