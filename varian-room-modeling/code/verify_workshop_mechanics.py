#!/usr/bin/env python3
"""Build the Stage 1 elicitation evidence sidecar.

This is a deterministic SOFTWARE_TEST_MONTE_CARLO demonstration, not evidence
from a real workshop.  It uses a deliberately specified positive desirability
offset and ordinary integer Likert thresholds; neither is estimated from
participants.  The structural hard limit is equally important: while a fixed
token budget eliminates Likert ceiling bunching and recovers ordinal/relative
budget shares under scarcity, it truncates cardinal willingness-to-pay whenever
a single dominant option warrants a larger share than the per-option or
per-voter token cap allows.  In particular, two *distinct* tokens per voter cap
any one option at 24 of 48 room tokens, or 50 percent.

The program reads only the four named public-data source artifacts.  It records
their exact JSON/CSV pointers and SHA-256 values, distinguishes public-study
data from this simulation, and refuses to substitute stale requested values for
the selected upstream values.  It does not claim that the simulation describes
an observed workshop or that either elicitation identifies cardinal WTP.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import shutil
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
deps = ROOT / ".runtime-deps"
if deps.exists() and str(deps) not in sys.path:
    sys.path.insert(0, str(deps))

from openpyxl import load_workbook

PUBLIC = Path("/Users/vserver/code/tooearlytosay-work/public/images/methodology/varian-room-modeling")
WORKBOOK = ROOT / "data/varian_room_workshop_template.xlsx"
WORKBOOK_SHEET = "3_Live_Comparative_Statics"
SEED = 20261128
N_ROOMS, N_PARTICIPANTS, N_OPTIONS = 2000, 24, 5
MU = np.array([3.2, 2.5, 1.9, 1.4, 1.1], dtype=float)
NOISE_SD, DESIRABILITY_OFFSET = 0.55, 3.0

PH = Path("/Users/vserver/code/tooearlytosay-analysis/public-health-regime-shifts/data/regime_comparison_summary.csv")
MCRR = Path("/Users/vserver/code/tooearlytosay-analysis/medicaid-managed-care-fraud-triage/outputs/tables/mcrr_key_numbers.json")
AI_LOCAL = Path("/Users/vserver/code/tooearlytosay-analysis/scale-dependent-complementarity-ai/data/results.json")
AI_PUBLIC = Path("/Users/vserver/code/tooearlytosay-work/public/images/methodology/scale-dependent-complementarity-ai/results.json")
AUDIT_LOCAL = Path("/Users/vserver/code/tooearlytosay-analysis/token-scaling-econometric-audit/data/results.json")
AUDIT_PUBLIC = Path("/Users/vserver/code/tooearlytosay-work/public/images/methodology/token-scaling-econometric-audit/results.json")
METADATA = [
    Path("/Users/vserver/code/tooearlytosay-work/public/research/health-policy/public-health-spending-regime-shifts/index.html"),
    Path("/Users/vserver/code/tooearlytosay-work/public/research/health-policy/medicaid-managed-care-fraud-triage/index.html"),
    Path("/Users/vserver/code/tooearlytosay-work/public/research/methodology/scale-dependent-complementarity-ai/index.html"),
    Path("/Users/vserver/code/tooearlytosay-work/public/research/methodology/token-scaling-econometric-audit/index.html"),
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pointer(obj: object, ptr: str) -> object:
    value = obj
    for part in ptr.lstrip("/").split("/"):
        value = value[int(part)] if isinstance(value, list) else value[part]  # type: ignore[index]
    return value


def require_close(label: str, got: float, expected: float, tol: float = 1e-12) -> None:
    if not math.isclose(float(got), expected, abs_tol=tol, rel_tol=0.0):
        raise RuntimeError(f"Source check failed for {label}: {got!r} != {expected!r}")


def source_record(path: Path, evidence_status: str, selected: dict[str, dict[str, object]]) -> dict[str, object]:
    return {"path": str(path), "sha256": sha256(path), "evidence_status": evidence_status, "selected": selected}


def workbook_illustration(upstream: dict[str, object]) -> dict[str, object]:
    """Read the saved workbook inputs and retain its two disclosed illustrations.

    The Stage 2 contract's 0.15/0.08 pair is an alternative manual-input
    scenario, not the workbook's saved 0.09/0.02 defaults. Formula values are
    evaluated independently here because openpyxl does not calculate Excel
    formula caches.
    """
    workbook = load_workbook(WORKBOOK, data_only=False, read_only=True, keep_vba=False)
    if workbook.sheetnames != ["1_Parameter_Audit_Cards", "2_Four_Line_Wedge_Table", WORKBOOK_SHEET]:
        raise RuntimeError("Workbook schema changed; cannot record illustration provenance")
    if workbook.vba_archive is not None or workbook._external_links:
        raise RuntimeError("Workbook must remain macro-free and without external links")
    ws = workbook[WORKBOOK_SHEET]
    cells = {cell: ws[cell].value for cell in ("B5", "B6", "B7", "B8", "B9", "B10", "B11", "B13")}
    expected = {
        "B5": "priority weight",
        "B6": 0.75,
        "B7": 0.84,
        "B8": 0.09,
        "B9": 0.02,
        "B10": "=B6",
        "B11": "=B7+B8-B9",
        "B13": '=CONCATENATE("When ",B5," changes from ",TEXT(B6,"0.00")," to ",TEXT(B7,"0.00"),", the net effective parameter changes from ",TEXT(B10,"0.00")," to ",TEXT(B11,"0.00"),".")',
    }
    if cells != expected:
        raise RuntimeError(f"Workbook saved inputs or formulas changed: {cells!r}")

    def scenario(selection_regime_shift: float, capacity_friction_offset: float) -> dict[str, object]:
        before_value = float(cells["B6"])
        after_value = float(cells["B7"])
        net_effective_parameter = round(after_value + selection_regime_shift - capacity_friction_offset, 12)
        if not math.isclose(net_effective_parameter, 0.91, abs_tol=1e-12, rel_tol=0.0):
            raise RuntimeError("Workbook illustration arithmetic no longer yields 0.91")
        return {
            "before_value": before_value,
            "after_value": after_value,
            "selection_regime_shift": selection_regime_shift,
            "capacity_friction_offset": capacity_friction_offset,
            "arithmetic": f"{after_value:.2f} + {selection_regime_shift:.2f} - {capacity_friction_offset:.2f}",
            "net_effective_parameter": net_effective_parameter,
        }

    ai_values = upstream["ai_complementarity"]["values"]
    population_interaction = float(ai_values["population_interaction"])
    selected_bundle_buyer_interaction = float(ai_values["four_choice_interaction"])
    derived_selection_shift = selected_bundle_buyer_interaction - population_interaction
    friction_offset = 0.0
    if not math.isclose(population_interaction + derived_selection_shift - friction_offset,
                        selected_bundle_buyer_interaction, abs_tol=1e-12, rel_tol=0.0):
        raise RuntimeError("Selection worksheet accounting identity failed")

    return {
        "evidence_status": "SOFTWARE_TEST_MONTE_CARLO; ILLUSTRATIVE_WORKBOOK_NOT_REAL_WORKSHOP_EVIDENCE",
        "source_workbook": {"path": str(WORKBOOK), "sha256": sha256(WORKBOOK), "sheet": WORKBOOK_SHEET},
        "actual_saved_formula": {"before_net_effective_parameter": cells["B10"], "after_net_effective_parameter": cells["B11"], "live_policy_sentence": cells["B13"]},
        "saved_workbook_defaults": scenario(float(cells["B8"]), float(cells["B9"])),
        "alternative_manual_input_scenario": scenario(0.15, 0.08),
        "selection_worksheet": {
            "evidence_status": "ACCOUNTING_IDENTITY_FROM_EXISTING_VERIFIED_SOURCE_SCALARS; MODEL_IMPLIED_NOT_NEW_ESTIMATION",
            "formula": "population_interaction + selection_shift - friction_offset = selected_bundle_buyer_interaction",
            "population_interaction": population_interaction,
            "derived_selection_shift": derived_selection_shift,
            "derived_selection_shift_display": round(derived_selection_shift, 2),
            "friction_offset": friction_offset,
            "friction_offset_interpretation": "Zero additional friction in this illustrative accounting row; the existing selected interaction already includes it.",
            "selected_bundle_buyer_interaction": selected_bundle_buyer_interaction,
        },
    }


def load_upstream() -> tuple[dict[str, object], list[dict[str, object]]]:
    rows = list(csv.DictReader(PH.open(encoding="utf-8")))
    selected_rows = {
        "pre_pandemic": next(r for r in rows if r["specification"].startswith("3. ")),
        "emergency_era": next(r for r in rows if r["specification"].startswith("9. ")),
        "pooled": next(r for r in rows if r["specification"].startswith("10. ")),
    }
    expected_regimes = {
        "pooled": {"N": 1163, "counties": "57", "ols_coef": -0.0243049629812522, "ols_se": 0.0297016366200252, "ols_p": 0.4131837201250274},
        "pre_pandemic": {"N": 943, "counties": "57", "ols_coef": -0.2379001839553469, "ols_se": 0.0775988083441089, "ols_p": 0.0021710945645243},
        "emergency_era": {"N": 220, "counties": "57", "ols_coef": 0.2474477443698344, "ols_se": 0.0757152786080914, "ols_p": 0.0010825875286192},
    }
    for name, expected in expected_regimes.items():
        row = selected_rows[name]
        if int(row["N"]) != expected["N"] or row["counties"] != expected["counties"]:
            raise RuntimeError(f"Source check failed for {name} N/counties")
        for key in ("ols_coef", "ols_se", "ols_p"):
            require_close(f"{name} {key}", float(row[key]), float(expected[key]))
    regime = {name: {k: (int(row[k]) if k == "N" else float(row[k]) if k in {"ols_coef", "ols_se", "ols_p"} else row[k])
                     for k in ("N", "counties", "years", "ols_coef", "ols_se", "ols_p", "specification")}
              for name, row in selected_rows.items()}

    mcrr = json.loads(MCRR.read_text())
    decomp = {
        "all": {"stage1": pointer(mcrr, "/decomp_50_all/cases_per_staff/log_var_share_pct"),
                "stage2": pointer(mcrr, "/decomp_50_all/indict_per_case/log_var_share_pct"),
                "stage3": pointer(mcrr, "/decomp_50_all/conv_per_indict/log_var_share_pct")},
        "fraud_only": {"stage1": pointer(mcrr, "/decomp_50_fraud/cases_per_staff/log_var_share_pct"),
                       "stage2": pointer(mcrr, "/decomp_50_fraud/indict_per_case/log_var_share_pct"),
                       "stage3": pointer(mcrr, "/decomp_50_fraud/conv_per_indict/log_var_share_pct")},
    }
    for key, expected in {"n": 443, "units": 51, "beta": -0.007, "se": 0.311, "p": 0.981}.items():
        got = mcrr["twfe_tot_comp"][key]
        if key in {"n", "units"} and got != expected:
            raise RuntimeError(f"Source check failed for MCRR {key}: {got!r}")
        if key not in {"n", "units"}: require_close(f"MCRR {key}", got, expected)
    for family, expected in {"all": (24.6, 75.4, -0.0), "fraud_only": (19.0, 84.2, -3.2)}.items():
        for stage, value in zip(("stage1", "stage2", "stage3"), expected):
            require_close(f"MCRR {family} {stage}", decomp[family][stage], value)

    ai = json.loads(AI_LOCAL.read_text())
    ai_public = json.loads(AI_PUBLIC.read_text())
    ai_pointers = {
        "four_choice_interaction": "/nber_table3_authentic/quotable/quarters/2026Q1/interaction_given_both",
        "four_choice_positive_share": "/nber_table3_authentic/quotable/pairs_2026Q1/Anthropic_x_OpenAI/positive_share_given_both",
        "eleven_choice_interaction": "/nber_table3_authentic/method_B/quarters/2026Q1/metrics/interaction_given_both",
        "eleven_choice_positive_share": "/nber_table3_authentic/method_B/pairs_2026Q1/Anthropic_x_OpenAI/metrics/positive_share_given_both",
        "population_interaction": "/nber_table3_authentic/method_B/quarters/2026Q1/metrics/Gamma",
        "eleven_choice_interaction_mcse": "/nber_table3_authentic/method_B/quarters/2026Q1/mcse/interaction_given_both",
        "eleven_choice_positive_share_mcse": "/nber_table3_authentic/method_B/pairs_2026Q1/Anthropic_x_OpenAI/mcse/positive_share_given_both",
    }
    ai_values = {key: pointer(ai, ptr) for key, ptr in ai_pointers.items()}
    for key, expected in {"population_interaction": -6.44, "four_choice_interaction": 2.545691124121368,
                          "four_choice_positive_share": 0.7479415073370393, "eleven_choice_interaction": 2.7673299796079474,
                          "eleven_choice_positive_share": 0.756314040463711, "eleven_choice_interaction_mcse": 0.16033320162375686,
                          "eleven_choice_positive_share_mcse": 0.016082107188274488}.items():
        require_close(f"AI {key}", ai_values[key], expected)
    expected_ai_public = {
        "2026Q1 selected four-choice interaction": ai_pointers["four_choice_interaction"],
        "2026Q1 selected eleven-choice interaction": ai_pointers["eleven_choice_interaction"],
        "2026Q1 selected eleven-choice interaction MCSE": "/nber_table3_authentic/method_B/quarters/2026Q1/mcse/interaction_given_both",
        "Anthropic × OpenAI four-choice positive share": ai_pointers["four_choice_positive_share"],
        "Anthropic × OpenAI eleven-choice positive share": ai_pointers["eleven_choice_positive_share"],
    }
    public_by_label = {entry["label"]: entry for entry in ai_public.get("plotted", [])}
    for label, ptr in expected_ai_public.items():
        entry = public_by_label.get(label)
        if not entry or entry.get("pointer") != ptr:
            raise RuntimeError(f"AI public sidecar lacks matching label/pointer for {label}")
        value_key = {"2026Q1 selected four-choice interaction": "four_choice_interaction", "2026Q1 selected eleven-choice interaction": "eleven_choice_interaction", "2026Q1 selected eleven-choice interaction MCSE": "eleven_choice_interaction_mcse", "Anthropic × OpenAI four-choice positive share": "four_choice_positive_share", "Anthropic × OpenAI eleven-choice positive share": "eleven_choice_positive_share"}[label]
        require_close(f"AI public magnitude {label}", entry["value"], abs(ai_values[value_key]))
        require_close(f"AI public signed {label}", entry["signed_value"], ai_values[value_key])

    audit = json.loads(AUDIT_LOCAL.read_text())
    audit_public = json.loads(AUDIT_PUBLIC.read_text())
    audit_pointers = {
        "literal_single_pass": "/arm_summary/mean_A/delivered_recall/literal_all_terms/macro/mean",
        "literal_four_pass": "/arm_summary/mean_B/delivered_recall/literal_all_terms/macro/mean",
        "concept_single_pass": "/arm_summary/mean_A/delivered_recall/macro/mean",
        "concept_four_pass": "/arm_summary/mean_B/delivered_recall/macro/mean",
        "concept_single_pass_claude": "/arm_summary/A_cl/delivered_recall/macro/mean",
        "concept_single_pass_codex": "/arm_summary/A_cx/delivered_recall/macro/mean",
        "concept_four_pass_claude": "/arm_summary/B_cl/delivered_recall/macro/mean",
        "concept_four_pass_codex": "/arm_summary/B_cx/delivered_recall/macro/mean",
        "literal_single_pass_micro_two_family": "/arm_summary/mean_A/delivered_recall/literal_all_terms/micro/fraction",
        "literal_four_pass_micro_two_family": "/arm_summary/mean_B/delivered_recall/literal_all_terms/micro/fraction",
        "literal_single_pass_micro_claude": "/arm_summary/A_cl/delivered_recall/literal_all_terms/micro/fraction",
        "literal_four_pass_micro_claude": "/arm_summary/B_cl/delivered_recall/literal_all_terms/micro/fraction",
    }
    audit_values = {key: pointer(audit, ptr) for key, ptr in audit_pointers.items()}
    for key, expected in {"literal_single_pass": 0.5083333333333333, "literal_four_pass": 0.6194444444444446,
                          "concept_single_pass": 0.9895833333333334, "concept_four_pass": 0.9916666666666667,
                          "concept_single_pass_claude": 1.0, "concept_single_pass_codex": 0.9791666666666666,
                          "concept_four_pass_claude": 1.0, "concept_four_pass_codex": 0.9833333333333333}.items():
        require_close(f"audit {key}", audit_values[key], expected)
    for key, expected in {"literal_single_pass_micro_two_family": 0.49722222222222223, "literal_four_pass_micro_two_family": 0.6,
                          "literal_single_pass_micro_claude": 0.5333333333333333, "literal_four_pass_micro_claude": 0.6444444444444445}.items(): require_close(f"audit {key}", audit_values[key], expected)
    expected_audit_public = {"Literal all-terms single-pass recall": audit_pointers["literal_single_pass"], "Literal all-terms four-pass recall": audit_pointers["literal_four_pass"],
                             "Concept groups single-pass recall": audit_pointers["concept_single_pass"], "Concept groups four-pass recall": audit_pointers["concept_four_pass"]}
    audit_public_by_label = {entry["label"]: entry for entry in audit_public.get("plotted", [])}
    for label, ptr in expected_audit_public.items():
        entry = audit_public_by_label.get(label)
        if not entry or entry.get("pointer") != ptr: raise RuntimeError(f"Audit public sidecar lacks matching label/pointer for {label}")
        key = {"Literal all-terms single-pass recall": "literal_single_pass", "Literal all-terms four-pass recall": "literal_four_pass", "Concept groups single-pass recall": "concept_single_pass", "Concept groups four-pass recall": "concept_four_pass"}[label]
        require_close(f"audit public magnitude {label}", entry["value"], abs(audit_values[key]))
        require_close(f"audit public signed {label}", entry["signed_value"], audit_values[key])

    meta = {}
    for path in METADATA:
        text = path.read_text(encoding="utf-8", errors="ignore").lower()
        meta[path.name + ":" + path.parent.name] = {
            "path": str(path),
            "reconciliation_flag_present": ("under reconciliation" in text or "not publicly reproduced" in text),
        }
    if any(v["reconciliation_flag_present"] for v in meta.values()):
        raise RuntimeError("An upstream article carries a reconciliation flag")

    sources = [
        source_record(PH, "PUBLIC_STUDY_DATA", {"selected_rows": {k: {"csv_specification": v["specification"]} for k, v in regime.items()}}),
        source_record(MCRR, "PUBLIC_STUDY_DATA", {"twfe": {"pointer": "/twfe_tot_comp"}, "decomposition": {"pointers": ["/decomp_50_all", "/decomp_50_fraud"]}}),
        source_record(AI_LOCAL, "PUBLIC_STUDY_DATA", {k: {"pointer": p, "raw_value": ai_values[k]} for k, p in ai_pointers.items()}),
        source_record(AI_PUBLIC, "PUBLIC_FIGURE_SIDECAR", {"validation": {"selected_values_present": True}}),
        source_record(AUDIT_LOCAL, "PUBLIC_STUDY_DATA", {k: {"pointer": p, "raw_value": audit_values[k]} for k, p in audit_pointers.items()}),
        source_record(AUDIT_PUBLIC, "PUBLIC_FIGURE_SIDECAR", {"validation": {"selected_values_present": True}}),
    ]
    requested = {"four_choice_interaction": 2.85, "eleven_choice_interaction": 3.01}
    mismatch = {k: {"requested_contract_value": v, "selected_source_value": ai_values[k],
                    "matches": math.isclose(v, float(ai_values[k]), abs_tol=1e-12)} for k, v in requested.items()}
    return {
        "regime_shifts": {**regime, "scope_context": {"county_count": 57, "balanced_crosswalk_alpine_exclusion": "contract-scoped description; selected CSV exposes county count but no named-exclusion field"}},
        "fraud_triage": {"twfe_total_convictions_per_staff": mcrr["twfe_tot_comp"], "variance_decomposition_pct": decomp,
                         "scope_context": {"state_years": mcrr["twfe_tot_comp"]["n"], "state_units": mcrr["twfe_tot_comp"]["units"],
                                           "decomposition_units": 50, "period_label": "2016-2024",
                                           "period_status": "contract-scoped label; the selected key-number JSON has no separate date field"}},
        "ai_complementarity": {"values": ai_values, "contract_reconciliation": mismatch},
        "concept_equivalence_audit": {"flawed_evaluation_packets": pointer(audit, "/arm_summary/mean_A/delivered_recall/macro/n"), "actual_deterministic_mutations": len(audit["diagnostics"]["per_flaw_detection_counts_by_block"]),
                                       "requested_contract_planted_flaws": 60, "requested_contract_count_matches_source": 60 == len(audit["diagnostics"]["per_flaw_detection_counts_by_block"]), "values": audit_values,
                                       "literal_apparent_gain_pp": (audit_values["literal_four_pass"] - audit_values["literal_single_pass"]) * 100,
                                       "concept_difference_pp": (audit_values["concept_four_pass"] - audit_values["concept_single_pass"]) * 100},
        "article_metadata_checks": meta,
    }, sources


def recover_top_two(scores: np.ndarray) -> bool:
    """True iff {0,1} is the top-two set and there is no tie at the 2/3 cutoff.

    A tie between the first and second option is allowed: it does not make the
    *set* ambiguous.  A tie involving the second/third cutoff does.
    """
    threshold = np.partition(scores, -2)[-2]
    above_or_at = set(np.flatnonzero(scores >= threshold).tolist())
    return above_or_at == {0, 1} and scores[1] > np.max(scores[2:])


def run_simulation(mu: np.ndarray, offset: float, rng: np.random.Generator) -> dict[str, object]:
    noise = rng.normal(0.0, NOISE_SD, size=(N_ROOMS, N_PARTICIPANTS, N_OPTIONS))
    perceived = mu + noise
    ratings = np.clip(np.floor(perceived + offset + 0.5), 1, 5).astype(int)
    rating_room_means = ratings.mean(axis=1)
    approval_room_shares = (ratings >= 4).mean(axis=1)
    token_counts = np.zeros((N_ROOMS, N_OPTIONS), dtype=int)
    choices = np.argsort(perceived, axis=2)[:, :, -2:]
    for room in range(N_ROOMS):
        np.add.at(token_counts[room], choices[room].ravel(), 1)
    if not np.all(token_counts.sum(axis=1) == 2 * N_PARTICIPANTS):
        raise RuntimeError("Token accounting failed")
    if np.any(token_counts > N_PARTICIPANTS):
        raise RuntimeError("Distinct-token ceiling failed")
    token_shares = token_counts / float(2 * N_PARTICIPANTS)
    return {
        "ratings_mean_mean": rating_room_means.mean(axis=0).tolist(),
        "ratings_mean_single": rating_room_means[0].tolist(),
        "top_two_box_approval_mean": approval_room_shares.mean(axis=0).tolist(),
        "top_two_box_approval_single": approval_room_shares[0].tolist(),
        "token_shares_mean": token_shares.mean(axis=0).tolist(),
        "token_shares_single": token_shares[0].tolist(),
        "token_counts_single": token_counts[0].tolist(),
        "top2_recovery_mean_rating_mean": float(np.mean([recover_top_two(row) for row in rating_room_means])),
        "top2_recovery_mean_rating_single": bool(recover_top_two(rating_room_means[0])),
        "top2_recovery_approval_mean": float(np.mean([recover_top_two(row) for row in approval_room_shares])),
        "top2_recovery_approval_single": bool(recover_top_two(approval_room_shares[0])),
        "top2_recovery_token_mean": float(np.mean([recover_top_two(row) for row in token_counts])),
        "top2_recovery_token_single": bool(recover_top_two(token_counts[0])),
    }


def main() -> int:
    upstream, sources = load_upstream()
    workbook = workbook_illustration(upstream)
    primary = run_simulation(MU, DESIRABILITY_OFFSET, np.random.default_rng(SEED))
    cardinal_mu = np.array([7.0, 1.0, 0.8, 0.7, 0.5])
    cardinal_seed = 20261129
    cardinal = run_simulation(cardinal_mu, DESIRABILITY_OFFSET, np.random.default_rng(cardinal_seed))
    sensitivity = {str(offset): run_simulation(MU, offset, np.random.default_rng(SEED))["top2_recovery_mean_rating_mean"]
                   for offset in (2.0, 3.0, 4.0)}
    output = {
        "schema_version": "stage1-varian-room-modeling-v1",
        "evidence_status": "SIMULATION_AND_VERIFIED_PUBLIC_STUDY_SCALARS; NOT_REAL_WORKSHOP_EVIDENCE",
        "build_context": {"visualization_guidelines_path": "/Users/vserver/code/tooearlytosay-work/01_design-system/VISUALIZATION_GUIDELINES.md",
                          "visualization_guidelines_status": "missing_at_stage1_build; applied explicit handoff-contract typography, palette, single-panel, and overlap constraints"},
        "simulation_design": {"seed": SEED, "n_rooms": N_ROOMS, "n_participants": N_PARTICIPANTS, "n_options": N_OPTIONS,
                              "mu": MU.tolist(), "perception_noise_sd": NOISE_SD, "desirability_offset": DESIRABILITY_OFFSET,
                              "likert_rule": "clip(floor(mu + noise + offset + 0.5), 1, 5)",
                              "likert_thresholds": [1.5, 2.5, 3.5, 4.5],
                              "token_rule": "two distinct highest-perceived options per voter",
                              "recovery_rule": "true set {Option 1, Option 2}; no tie at Option 2/Option 3 cutoff; ties internal to top-two set allowed"},
        "primary_simulation": primary,
        "offset_sensitivity": {"status": "calibration_dependence_disclosure", "mean_rating_top2_recovery_by_offset": sensitivity},
        "cardinal_dominant_option_sweep": {"mu": cardinal_mu.tolist(), "option1_true_cardinal_share": 0.7,
                                             "option1_token_share_cap": 0.5, "cap_gap_percentage_points": 20.0,
                                             "seed": cardinal_seed, "room_tokens": 48, "per_option_token_max": 24, "simulation": cardinal,
                                             "hard_limit": "The distinct-token rule prevents Option 1 from receiving its 70% cardinal share."},
        "upstream": upstream,
        "sources": sources,
        "workbook_illustration": workbook,
        "plotted": [],
    }
    # Top-level plotted scalars make the numeric-provenance checker bind every data mark used by figures.
    plotted_specs = [
        ("Likert approval Option 1", primary["top_two_box_approval_mean"][0]), ("Likert approval Option 2", primary["top_two_box_approval_mean"][1]),
        ("Likert approval Option 3", primary["top_two_box_approval_mean"][2]), ("Likert approval Option 4", primary["top_two_box_approval_mean"][3]),
        ("Likert approval Option 5", primary["top_two_box_approval_mean"][4]), ("Token share Option 1", primary["token_shares_mean"][0]),
        ("Token share Option 2", primary["token_shares_mean"][1]), ("Token share Option 3", primary["token_shares_mean"][2]),
        ("Token share Option 4", primary["token_shares_mean"][3]), ("Token share Option 5", primary["token_shares_mean"][4]),
        ("Regime pooled slope (negative magnitude)", upstream["regime_shifts"]["pooled"]["ols_coef"]), ("Regime pre-pandemic slope (negative magnitude)", upstream["regime_shifts"]["pre_pandemic"]["ols_coef"]),
        ("Regime emergency slope", upstream["regime_shifts"]["emergency_era"]["ols_coef"]), ("Selection population interaction (negative magnitude)", upstream["ai_complementarity"]["values"]["population_interaction"]),
        ("Selection bundle-buyer interaction", upstream["ai_complementarity"]["values"]["four_choice_interaction"]),
        ("Literal single-pass recall", upstream["concept_equivalence_audit"]["values"]["literal_single_pass"]),
        ("Literal four-pass recall", upstream["concept_equivalence_audit"]["values"]["literal_four_pass"]),
        ("Concept single-pass recall", upstream["concept_equivalence_audit"]["values"]["concept_single_pass"]),
        ("Concept four-pass recall", upstream["concept_equivalence_audit"]["values"]["concept_four_pass"]),
        ("Triage Stage 1", upstream["fraud_triage"]["variance_decomposition_pct"]["all"]["stage1"]),
        ("Triage Stage 2", upstream["fraud_triage"]["variance_decomposition_pct"]["all"]["stage2"]),
        ("Triage Stage 3", upstream["fraud_triage"]["variance_decomposition_pct"]["all"]["stage3"]),
    ]
    for i, (label, value) in enumerate(plotted_specs):
        stored_value, signed_value = (abs(value), value) if value < 0 else (value, value)
        output[f"plotted_{i:03d}"] = stored_value
        output["plotted"].append({"label": label, "value": stored_value, "signed_value": signed_value})
    target = ROOT / "data/results.json"
    target.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    PUBLIC.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(target, PUBLIC / "results.json")
    print(f"Wrote {target} and byte-identical public mirror; token recovery={primary['top2_recovery_token_mean']:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
